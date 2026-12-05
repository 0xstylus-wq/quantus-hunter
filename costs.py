#!/usr/bin/env python3
"""
Agente D — Stress test de costos de transaccion realistas para los finalistas.

1) Corwin-Schultz high-low spread estimator (20-day windows, single + paired days)
   sobre NUESTROS propios datos -> spread implícito % por símbolo.
2) Barrido de comision {5, 10, 20} bps/side para los top-8 finalistas (engine.run_strategy).
3) Modelo de slippage adverso en next_open: buy open + s*ATR14%, sell exit - s*ATR14%,
   con loop de trades reimplementado localmente (copia de engine.run_strategy + termino
   de slippage; engine.py NO se toca).
4) Tabla break-even: costo maximo por side donde cada finalista aun supera 0% y +100%.

Salida: cache/costs_results.json + COSTS_D.md
"""
import json, os, math, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from engine import load_universe, run_strategy, sma, rsi, vol14, atr  # noqa: E402

OUT = os.path.join(BASE, "cache", "costs_results.json")

# ---------------------------------------------------------------------------
# Finalistas: top-8 por agg.ret_net en cache/results.json.
# Los 'catalog' se reconstruyen de catalog.CATALOG; los web desde cache/queue.json (items kind spec::*).
# ---------------------------------------------------------------------------
def load_finalists():
    res = json.load(open(os.path.join(BASE, "cache", "results.json")))
    ranked = sorted(res.items(), key=lambda kv: -kv[1].get("agg", {}).get("ret_net", -9e9))[:15]  # FIX cobertura 2026-12-04: top-8 -> top-15

    from catalog import CATALOG
    queue = json.load(open(os.path.join(BASE, "cache", "queue.json")))
    web_specs = {k[len("spec::"):]: v["spec"] for k, v in queue.items()
                 if isinstance(v, dict) and "spec" in v}

    finalists = []
    for key, rec in ranked:
        name = key.replace("web:spec::", "")
        # FIX 2026-12-04: el top-8 ahora incluye filas kind_bb2 (Bollinger/Williams IBS) que no
        # tienen spec engine-style ni en CATALOG ni en queue — se salta gracefully en vez de KeyError.
        if rec.get("kind") == "catalog":
            if name not in CATALOG:
                continue
            spec = CATALOG[name]
        elif rec.get("kind", "").startswith("catalog_bb"):
            continue   # runners bb no son engine-style; costs los audita aparte si se necesita
        else:
            if name not in web_specs:
                continue
            spec = web_specs[name]
        # sanity: recomputar con comision base debe reproducir agg.ret_net del cache
        finalists.append(dict(key=key, name=name, kind=rec["kind"], spec=spec,
                              cached_agg=rec["agg"]))
    return finalists

# ---------------------------------------------------------------------------
# 1) Corwin-Schultz (2003) high-low spread estimator.
#    Para ventana de n dias, con O_i = ln(Hi/Li) y para pares de dias consecutivos:
#      beta_i = ln(H_{i-1}/L_i) * ln(L_i/H_{i-1})  si Hi>=H_{i-1} y Li>=L_{i-1}, else 0
#      B_n = (sum beta)/(n-1);  gamma_n = (mean O)^2 * ln(n)/ln(2)
#      S_t = [sqrt(gamma_n + B_n) - sqrt(B_n)] / (3 - 2*sqrt(2))   (fraccion del precio, total ventana)
#    Forma estandar: para n fijo se compara S_{t+1} vs S_t -> spread por dia ~ S_{t+1}-S_t.
# ---------------------------------------------------------------------------
def corwin_schultz(rows, n=20):
    """Retorna lista de spreads diarios (fraccion 0..1) via la forma estandar n-fija."""
    def s_window(t):
        Os = []; betas = []
        for i in range(t - n + 2, t + 1):
            hi, lo = rows[i]["h"], rows[i]["l"]
            hprev, lprev = rows[i - 1]["h"], rows[i - 1]["l"]
            Os.append(math.log(hi / lo))
            if hi >= hprev and lo >= lprev:
                betas.append(math.log(hprev / lo) * math.log(lo / hprev))
            else:
                betas.append(0.0)
        mean_o = sum(Os) / len(Os)
        beta_bar = sum(betas) / (n - 1)
        gamma_n = (mean_o ** 2) * math.log(n) / math.log(2.0)
        if gamma_n + beta_bar < 0:
            return None
        return (math.sqrt(max(gamma_n + beta_bar, 0.0)) - math.sqrt(max(beta_bar, 0.0))) / (3.0 - 2.0 * math.sqrt(2.0))

    out = []
    prev = s_window(n - 1)
    for t in range(n, len(rows)):
        cur = s_window(t)
        if cur is not None and prev is not None:
            out.append(cur - prev)
        if cur is not None:
            prev = cur
    return out

def _s_window_static(rows, n, t):
    """S_t de Corwin-Schultz para la ventana que termina en t (forma no-estandar)."""
    Os = []; betas = []
    for i in range(t - n + 2, t + 1):
        hi, lo = rows[i]["h"], rows[i]["l"]
        hprev, lprev = rows[i - 1]["h"], rows[i - 1]["l"]
        Os.append(math.log(hi / lo))
        if hi >= hprev and lo >= lprev:
            betas.append(math.log(hprev / lo) * math.log(lo / hprev))
        else:
            betas.append(0.0)
    mean_o = sum(Os) / len(Os)
    beta_bar = sum(betas) / (n - 1)
    gamma_n = (mean_o ** 2) * math.log(n) / math.log(2.0)
    if gamma_n + beta_bar < 0:
        return None
    return (math.sqrt(max(gamma_n + beta_bar, 0.0)) - math.sqrt(max(beta_bar, 0.0))) / (3.0 - 2.0 * math.sqrt(2.0))

def median(xs):
    xs = sorted(xs)
    m = len(xs)
    if not m: return None
    return xs[m // 2] if m % 2 else 0.5 * (xs[m // 2 - 1] + xs[m // 2])

# ---------------------------------------------------------------------------
# 3) Loop de trades local con slippage (copia fiel de engine.run_strategy,
#    mas termino adverso s*ATR14 en entrada/salida market a open/cierre).
# ---------------------------------------------------------------------------
def setup_ok_at(rows, closes, ind, spec, i):
    """Copia exacta de engine.setup_ok_at para no importar efectos; delegamos igual."""
    from engine import setup_ok_at as eng_setup
    return eng_setup(rows, closes, ind, spec, i)

def run_strategy_slip(strat, data, commission=0.0, slip_s=0.0):
    """Igual que engine.run_strategy pero con slippage adverso:
       px_in  = open * (1 + slip_s*atr_pct)   (compra mas cara)
       px_out = exit_px * (1 - slip_s*atr_pct) (vende mas barata)
       atr_pct = ATR14(setup-bar)/close. El SL/TP se calculan contra px_in ajustado? No:
       coherencia con el engine -> niveles SL/TP sobre el fill real (px_in deslizante),
       que es lo que veria un trader real."""
    per_sym = {}
    for sym in strat.get("universe", []):
        if sym not in data: continue
        rows = data[sym]
        closes = [r["c"] for r in rows]
        n = len(rows)
        f = strat.get("filter")
        ind = {}
        ind["sma_f"] = sma(closes, f["n"]) if f and f["kind"] == "sma" else [None] * n
        need_rsi = strat["setup"]["kind"] == "rsi_dip"
        ind["rsi"] = rsi(closes, strat["setup"].get("n", 14), strat["setup"].get("rsi_kind", "wilder")) if need_rsi else [None] * n
        # FIX paridad engine 2026-12-04: golden_cross necesita sma_fast/sma_slow; death_cross 
        # es su salida espejo. Sin esto, costs.py no puede auditar la fila golden_cross.
        if strat["setup"]["kind"] == "golden_cross":
            ind["sma_fast"] = sma(closes, strat["setup"].get("n", 50))
            ind["sma_slow"] = sma(closes, strat["setup"].get("slow", 200))
        ex = strat["exit"]
        exit_sma_n = ex["n"] if ex["kind"] in ("above_sma", "below_sma") else None
        ind["sma_x"] = sma(closes, exit_sma_n) if exit_sma_n else [None] * n

        setups = set()
        for i in range(30, n):
            if f and f["kind"] == "sma" and (ind["sma_f"][i] is None or closes[i] <= ind["sma_f"][i]):
                continue
            if setup_ok_at(rows, closes, ind, strat["setup"], i):
                setups.add(i)

        trades = []
        i = 0
        while i < n - 1:
            if i in setups:
                s = i
                e = i if strat.get("entry") == "same_close" else i + 1
                if e >= n: break
                px_raw = closes[s] if strat.get("entry") == "same_close" else rows[e]["o"]
                a = atr(rows, s)
                apct = (a / px_raw) if (a is not None and px_raw > 0) else 0.0
                slip_in = slip_s * apct
                px_in = px_raw * (1 + slip_in)
                slv = strat.get("sl")
                if slv is None: sl = -1.0
                elif slv["mode"] == "pct":  sl = px_in * (1 - slv["v"] / 100.0)
                elif slv["mode"] == "vol14":
                    v = vol14(closes, s)
                    if v is None: i += 1; continue
                    sl = px_in * (1 - slv["mult"] * v)
                elif slv["mode"] == "atr14":
                    if a is None: i += 1; continue
                    sl = px_in * (1 - slv["mult"] * a / px_in)
                else: raise ValueError(slv["mode"])
                tp = ex.get("tp_pct")
                exit_px, exit_i, reason = None, None, None
                j = e
                while j < n:
                    r = rows[j]
                    if sl > 0 and r["l"] <= sl:
                        # GAP-THROUGH FIX (alineado con engine.py 2026-12-04): si el open ya 
                        # salta el stop, se ejecuta en el open (peor), no en el stop exacto.
                        exit_px = r["o"] if r["o"] < sl else sl
                        exit_i, reason = j, "SL"; break
                    if tp and r["h"] >= px_in * (1 + tp / 100.0):
                        exit_px, exit_i, reason = px_in * (1 + tp / 100.0), j, "TP"; break
                    if ex["kind"] == "above_sma" and j > e and ind["sma_x"][j - 1] is not None and closes[j - 1] > ind["sma_x"][j - 1]:
                        exit_px, exit_i, reason = r["o"], j, "EXIT"; break
                    if ex["kind"] == "below_sma" and j > e and ind["sma_x"][j - 1] is not None and closes[j - 1] < ind["sma_x"][j - 1]:
                        exit_px, exit_i, reason = r["o"], j, "EXIT"; break
                    if ex["kind"] == "death_cross" and j > e and None not in (ind.get("sma_fast", [None]*n)[j - 1], ind.get("sma_slow", [None]*n)[j - 1], ind.get("sma_fast", [None]*n)[j - 2], ind.get("sma_slow", [None]*n)[j - 2]):
                        # FIX lookahead 2026-12-05 (auditoria P0-5): parity con engine.py — el cruce
                        # se detecta con cierres de j-1/j-2 y se ejecuta al open de j. Antes usaba
                        # sma[j] (cierre de la vela de ejecución) = look-ahead imposible en vivo.
                        if ind["sma_fast"][j - 1] <= ind["sma_slow"][j - 1] and ind["sma_fast"][j - 2] > ind["sma_slow"][j - 2]:
                            exit_px, exit_i, reason = r["o"], j, "EXIT"; break
                    if ex["kind"] == "max_hold" and j >= e + ex["days"]:
                        exit_px, exit_i, reason = closes[j], j, "TIME"; break
                    # FIX paridad engine 2026-12-04 (auditor A hallazgo a): tp_sl con max_hold_days.
                    # Sin esto, las 6 specs tp_sl divergian del engine en el control s=0 y sus
                    # columnas de estres de costos estaban infladas (+34pp a +270pp).
                    if ex["kind"] == "tp_sl" and ex.get("max_hold_days") and j >= e + ex["max_hold_days"]:
                        exit_px, exit_i, reason = closes[j], j, "TIME"; break
                    j += 1
                if exit_px is None:
                    exit_px, exit_i, reason = rows[n - 1]["c"], n - 1, "OPEN"
                # slippage adverso en la salida (mismo ATR% de la barra de setup)
                px_out = exit_px * (1 - slip_s * apct)
                gross = (px_out / px_in - 1.0) * 100   # 'gross' aqui ya incluye slippage
                net = ((px_out * (1 - commission)) / (px_in / (1 - commission)) - 1.0) * 100
                lev = strat.get("leverage", 1)
                trades.append(dict(gross=gross * lev if lev != 1 else gross,
                                   net=net * lev if lev != 1 else net))
                i = exit_i + 1 if reason != "OPEN" else n
            else:
                i += 1

        eq_n = peak = 1.0; dd = 0.0
        for t in trades:
            eq_n *= (1 + t["net"] / 100)
            peak = max(peak, eq_n); dd = max(dd, (peak - eq_n) / peak * 100)
        per_sym[sym] = dict(n=len(trades), ret_net=(eq_n - 1) * 100, dd=dd)
    return per_sym

def agg(per_sym):
    """Agregado identico al de run_all/report: geo media entre simbolos."""
    if not per_sym: return None
    prod = 1.0; ntot = 0
    for s in per_sym.values():
        prod *= (1 + s["ret_net"] / 100); ntot += s["n"]
    geo = (prod ** (1.0 / len(per_sym)) - 1) * 100
    dd = max(s["dd"] for s in per_sym.values())
    return dict(n=ntot, ret_net=geo, dd=dd)

# ---------------------------------------------------------------------------
def bisect_cost(strat, data, target):
    """Costo maximo por side (fraccion) donde agg.ret_net >= target."""
    lo, hi = 0.0, 0.05
    r_lo = agg(run_strategy(strat, data, commission=lo))
    if r_lo["ret_net"] < target: return None
    for _ in range(24):
        mid = (lo + hi) / 2
        r = agg(run_strategy(strat, data, commission=mid))
        if r["ret_net"] >= target: lo = mid
        else: hi = mid
    return lo

def main():
    data = load_universe()
    out = {}

    # ---- 1) Corwin-Schultz -------------------------------------------------
    spread_est = {}
    for sym, rows in data.items():
        sp_full = corwin_schultz(rows, n=20)   # forma estandar: S_{t+1}-S_t (diario, puede ser negativo)
        sp_win = []                             # variante "por dia": ventana completa / (n-1), cota superior sesgada
        for t in range(19, len(rows)):
            v = _s_window_static(rows, 20, t)
            if v is not None: sp_win.append(v / 19.0)
        srt = sorted(sp_full)
        med = median(sp_full)
        spread_est[sym] = dict(
            windows=len(sp_full),
            cs_daily_median_pct=round(med * 100, 4),
            cs_daily_p25_pct=round(srt[len(srt)//4] * 100, 4),
            cs_daily_p75_pct=round(srt[3*len(srt)//4] * 100, 4),
            cs_window_scaled_median_pct=round(median(sp_win) * 100, 4),
        )
    out["corwin_schultz"] = spread_est

    # ---- finalistas ---------------------------------------------------------
    finalists = load_finalists()

    # sanity: reproducir ret_net del cache con comision 0.0005
    for f in finalists:
        r = agg(run_strategy(f["spec"], data, commission=0.0005))
        f["repro_ret_net"] = round(r["ret_net"], 1)

    # ---- 2) barrido de comision --------------------------------------------
    COMM_LEVELS = [0.0005, 0.001, 0.002]
    for f in finalists:
        sweep = {}
        for c in COMM_LEVELS:
            r = agg(run_strategy(f["spec"], data, commission=c))
            sweep[str(c)] = dict(ret_net=round(r["ret_net"], 1), dd=round(r["dd"], 1))
        f["comm_sweep"] = sweep
        f["dies_at_20bps"] = sweep["0.002"]["ret_net"] < 50.0

    # ---- 3) slippage-at-open -------------------------------------------------
    for f in finalists:
        slipres = {}
        for s in (0.02, 0.05):
            r = agg(run_strategy_slip(f["spec"], data, commission=0.0005, slip_s=s))
            slipres[str(s)] = dict(ret_net=round(r["ret_net"], 1), dd=round(r["dd"], 1))
        # control: s=0 debe casar con engine a comision 0.0005
        r0 = agg(run_strategy_slip(f["spec"], data, commission=0.0005, slip_s=0.0))
        f["slip"] = {"control_s0": round(r0["ret_net"], 1), **slipres}

    # ---- all-in realista ~0.15%/side (comision ya incluida en el barrido; aqui
    #        modelamos comision 0.0002 + half-spread/slippage residual 0.0013 via s) --
    for f in finalists:
        r = agg(run_strategy_slip(f["spec"], data, commission=0.0002, slip_s=0.05))
        # s=0.05 * ATR% ~ slippage; ademas sumamos half-spread cap 0.03%/side como comision extra:
        r_allin = agg(run_strategy_slip(f["spec"], data, commission=0.0013, slip_s=0.02))
        f["all_in"] = dict(s05_c0002=round(r["ret_net"], 1), s02_c0013=round(r_allin["ret_net"], 1))

    # ---- 4) break-even -------------------------------------------------------
    for f in finalists:
        be0 = bisect_cost(f["spec"], data, 0.0)
        be100 = bisect_cost(f["spec"], data, 100.0)
        f["breakeven"] = dict(
            vs_zero_pct_side=round(be0 * 100, 3) if be0 is not None else None,
            vs_100pct_pct_side=round(be100 * 100, 3) if be100 is not None else None,
        )

    out["finalists"] = finalists
    json.dump(out, open(OUT, "w"), indent=1)

    # ---- console summary -----------------------------------------------------
    print("== Corwin-Schultz spread %/dia (mediana por simbolo) ==")
    for sym, v in sorted(spread_est.items()):
        print(f"  {sym}: daily median={v['cs_daily_median_pct']:.4f}%  p25-p75=[{v['cs_daily_p25_pct']:.4f}, {v['cs_daily_p75_pct']:.4f}] | window/19 med={v['cs_window_scaled_median_pct']:.4f}% n={v['windows']}")
    print("\n== Finalistas ==")
    for f in finalists:
        cs = f["comm_sweep"]; sl = f["slip"]
        print(f"\n{f['name']} [{f['kind']}] repro={f['repro_ret_net']} (cache {f['cached_agg']['ret_net']})")
        print(f"  comm .05%: {cs['0.0005']['ret_net']:>8} dd {cs['0.0005']['dd']} | "
              f".10%: {cs['0.001']['ret_net']:>8} | .20%: {cs['0.002']['ret_net']:>8}  dies@.20%={f['dies_at_20bps']}")
        print(f"  slip s=0 ctrl {sl['control_s0']} | s=.02: {sl['0.02']['ret_net']:>8} | s=.05: {sl['0.05']['ret_net']:>8}")
        print(f"  all-in ~0.15%/side: {f['all_in']}")
        print(f"  break-even/side: zero={f['breakeven']['vs_zero_pct_side']}%  +100%={f['breakeven']['vs_100pct_pct_side']}%")

if __name__ == "__main__":
    main()
