"""
Agente F — barrido final de la familia RSI(2) + tp_sl.

- Grid: level {10,15,20} x TP {4,6,8} x SL {pct2,pct3,pct4,atr14*1.5} x max_hold {10,20,30,None}
        x universe {all4, SPY+QQQ}  = 216 configs
- Comision realista: 0.001 por lado.
- Evaluacion: FULL (2000-2026), IS (<2016), OOS (>=2016) y las 3 ventanas walk-forward
  (test 2011-15, 2016-20, 2021-26; filas separadas por anio, igual que engine._split).
- Ranking: minimo net_geo entre las 3 ventanas (peor ventana primero), exige n_full>=300
  y net_geo>0 en las 3.
- Paso 3: overlay de regimen (puerta de volatilidad) reimplementando el loop de run_strategy
  con un array entry_ok; engine.py NO se modifica.

Puerta de volatilidad (solo paso 3): entrada permitida en la vela de setup i si
  vol14(i) > mediana de los ultimos 60 valores de vol14 (incluido el actual) y vol14(i) < 0.40.
vol14 = desviacion estandar de retornos diarios x sqrt(252).
"""
import json, os, math, itertools
from statistics import median

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.insert(0, HERE)
from engine import load_universe, rsi  # reutilizo carga e indicadores del engine

COMM = 0.001
WINDOWS = [(2011, 2016), (2016, 2021), (2021, 9999)]  # [start_year, end_year)


def atr_series(rows, n=14):
    """ATR simple n-periodos en cada indice (igual que engine.atr)."""
    out = [None] * len(rows)
    trs = [0.0] * len(rows)
    for i in range(1, len(rows)):
        r = rows[i]; pc = rows[i-1]['c']
        trs[i] = max(r['h'] - r['l'], abs(r['h'] - pc), abs(r['l'] - pc))
    run = 0.0
    for i in range(1, len(rows)):
        run += trs[i]
        if i > n: run -= trs[i - n]
        if i >= n: out[i] = run / n
    return out


def vol_gate_series(closes):
    """entry_ok[i] segun puerta de volatilidad; None si vol no computable."""
    n = len(closes)
    vols = [None] * n
    for i in range(14, n):
        rets = [closes[k] / closes[k-1] - 1.0 for k in range(i - 13, i + 1)]
        m = sum(rets) / 14.0
        var = sum((x - m) ** 2 for x in rets) / 13.0
        vols[i] = math.sqrt(var) * math.sqrt(252.0)
    ok = [False] * n
    med60 = [None] * n
    for i in range(n):
        if vols[i] is None: continue
        w = [v for v in vols[max(0, i - 59):i + 1] if v is not None]
        if len(w) < 40: continue
        med60[i] = median(w)
        ok[i] = vols[i] > med60[i] and vols[i] < 0.40
    return ok


def run_one(rows, level, tp, sl_spec, max_hold, gated, vol_scale=None):
    """Loop identico a engine.run_strategy para un simbolo, con entry_ok opcional.
    Devuelve tambien la curva de equity por trade (para DD compuesto de cartera)."""
    closes = [r['c'] for r in rows]
    n = len(rows)
    rs = rsi(closes, 2)
    atrs = atr_series(rows) if sl_spec and sl_spec['mode'] == 'atr14' else None
    entry_ok = vol_gate_series(closes) if gated else None
    vols = vol14_std(closes) if vol_scale else None

    setups = set()
    for i in range(30, n):
        r = rs[i]
        if r is not None and r < level:
            setups.add(i)

    trades = []
    dates = []
    eq_curve = [1.0]
    i = 0
    while i < n - 1:
        if i in setups and (entry_ok is None or entry_ok[i]):
            s = i
            e = i + 1
            if e >= n: break
            px_in = rows[e]['o']
            if sl_spec is None:
                sl = -1.0
            elif sl_spec['mode'] == 'pct':
                v = sl_spec['v']
                if vol_scale and vols[s] is not None:
                    f = max(0.6, min(1.8, vols[s] / 0.025))
                    v = v * f
                sl = px_in * (1 - v / 100.0)
            else:  # atr14 calculado en la vela de setup, como el engine
                a = atrs[s]
                if a is None:
                    i += 1; continue
                sl = px_in * (1 - sl_spec['mult'] * a / px_in)
            tp_px = px_in * (1 + tp / 100.0)
            exit_px, exit_i = None, None
            j = e
            while j < n:
                r = rows[j]
                if sl > 0 and r['l'] <= sl:
                    exit_px, exit_i = sl, j; break
                if r['h'] >= tp_px:
                    exit_px, exit_i = tp_px, j; break
                if max_hold and j >= e + max_hold:
                    exit_px, exit_i = closes[j], j; break
                j += 1
            if exit_px is None:
                exit_px, exit_i = rows[n-1]['c'], n - 1
            net = ((exit_px * (1 - COMM)) / (px_in / (1 - COMM)) - 1.0) * 100
            trades.append(net)
            dates.append(rows[exit_i]['date'])
            eq_curve.append(eq_curve[-1] * (1 + net / 100))
            i = exit_i + 1
        else:
            i += 1

    eq = peak = 1.0; dd = 0.0
    for t in trades:
        eq *= (1 + t / 100); peak = max(peak, eq); dd = max(dd, (peak - eq) / peak * 100)
    return dict(n=len(trades), ret_net=(eq - 1) * 100, dd=dd, curve=list(zip(dates, eq_curve[1:])))


def vol14_std(closes):
    out = [None] * len(closes)
    for i in range(14, len(closes)):
        rets = [closes[k] / closes[k-1] - 1.0 for k in range(i - 13, i + 1)]
        m = sum(rets) / 14.0
        out[i] = math.sqrt(sum((x - m) ** 2 for x in rets) / 13.0) * math.sqrt(252.0)
    return out


def portfolio_stats(data_univ, level, tp, sl_spec, max_hold, gated=False, vol_scale=None):
    """Cartera: capital repartido a partes iguales entre K simbolos; cada posicion usa 1/K.
    Ejecuta una vez por simbolo y compone la curva comun por fecha de cierre."""
    runs = {s: run_one(rows, level, tp, sl_spec, max_hold, gated, vol_scale) for s, rows in data_univ.items()}
    per = {s: dict(n=r['n'], ret_net=r['ret_net'], dd=r['dd']) for s, r in runs.items()}
    K = len(runs)
    ptrs = {s: 0 for s in runs}
    eqs = {s: 1.0 for s in runs}
    alldates = sorted({d for r in runs.values() for d, _ in r['curve']})
    total_dd = 0.0; peak = 1.0; final_eq = 1.0
    for d in alldates:
        tot = 0.0
        for s in runs:
            cv = runs[s]['curve']
            while ptrs[s] < len(cv) and cv[ptrs[s]][0] <= d:
                eqs[s] = cv[ptrs[s]][1]; ptrs[s] += 1
            tot += (eqs[s] - 1.0) / K
        total_eq = 1.0 + tot
        peak = max(peak, total_eq); total_dd = max(total_dd, (peak - total_eq) / peak * 100)
        final_eq = total_eq
    geo = agg(per)
    return dict(n=geo['n'], net_geo=geo['net_geo'], dd_per_sym=geo['dd'], dd_port=total_dd,
                ret_port=(final_eq - 1) * 100, per={k: round(v['ret_net'], 1) for k, v in per.items()})


def agg(per_sym):
    ns = sum(v['n'] for v in per_sym.values())
    geos = [v['ret_net'] for v in per_sym.values()]
    geo = (math.prod(1 + g / 100 for g in geos) ** (1.0 / len(geos)) - 1) * 100 if geos else None
    return dict(n=ns, net_geo=geo, dd=max((v['dd'] for v in per_sym.values()), default=0.0),
                per={k: round(v['ret_net'], 1) for k, v in per_sym.items()})


def split_rows(data, y0, y1):
    return {s: [r for r in rows if y0 <= int(r['date'][:4]) < y1] for s, rows in data.items()}


def evaluate(data_univ, level, tp, sl_spec, max_hold, gated=False):
    out = {}
    out['full'] = agg({s: run_one(rows, level, tp, sl_spec, max_hold, gated) for s, rows in data_univ.items()})
    is_d = split_rows(data_univ, 0, 2016); oos_d = split_rows(data_univ, 2016, 9999)
    out['IS'] = agg({s: run_one(rows, level, tp, sl_spec, max_hold, gated) for s, rows in is_d.items()})
    out['OOS'] = agg({s: run_one(rows, level, tp, sl_spec, max_hold, gated) for s, rows in oos_d.items()})
    wins = []
    for (y0, y1) in WINDOWS:
        wd = split_rows(data_univ, y0, y1)
        w = agg({s: run_one(rows, level, tp, sl_spec, max_hold, gated) for s, rows in wd.items()})
        wins.append(w)
    out['W1'], out['W2'], out['W3'] = wins
    wg = [w['net_geo'] for w in wins]
    out['worst_window'] = min(wg) if all(g is not None for g in wg) else None
    return out


def slname(sl):
    return f"pct{sl['v']:g}" if sl['mode'] == 'pct' else f"atr14x{sl['mult']:g}"


def main():
    data = load_universe(("SPY", "QQQ", "DIA", "IWM"))
    print("loaded:", {s: len(r) for s, r in data.items()})

    # sanity: el motor local debe reproducir el engine para la baseline (comm 0.001)
    from engine import run_strategy
    base = dict(universe=["SPY", "QQQ", "DIA", "IWM"], filter=None,
                setup={"kind": "rsi_dip", "n": 2, "level": 15}, entry="next_open",
                exit={"kind": "tp_sl", "tp_pct": 6, "max_hold_days": 30}, sl={'mode': 'pct', 'v': 3})
    eng = agg(run_strategy(base, data, COMM))
    loc = evaluate(data, 15, 6, {'mode': 'pct', 'v': 3.0}, 30)['full']
    print("sanity engine:", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in eng.items() if k != 'per'})
    print("sanity local :", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in loc.items() if k != 'per'})

    levels = [10, 15, 20]
    tps = [4, 6, 8]
    sls = [{'mode': 'pct', 'v': 2.0}, {'mode': 'pct', 'v': 3.0}, {'mode': 'pct', 'v': 4.0},
           {'mode': 'atr14', 'mult': 1.5}]
    holds = [10, 20, 30, None]
    univs = {"all4": ["SPY", "QQQ", "DIA", "IWM"], "spyqqq": ["SPY", "QQQ"]}

    results = []
    for level, tp, sl, mh, (un, syms) in itertools.product(levels, tps, sls, holds, univs.items()):
        du = {s: data[s] for s in syms}
        r = evaluate(du, level, tp, sl, mh)
        results.append(dict(level=level, tp=tp, sl=slname(sl), max_hold=mh, universe=un, **r))

    elig = [r for r in results if r['full']['n'] >= 300 and r['worst_window'] is not None
            and r['W1']['net_geo'] > 0 and r['W2']['net_geo'] > 0 and r['W3']['net_geo'] > 0]
    elig.sort(key=lambda r: -r['worst_window'])
    top = elig[:15]

    print(f"\nconfigs={len(results)} eligible={len(elig)}")
    hdr = f"{'lvl':>3} {'tp':>2} {'sl':>9} {'hold':>4} {'univ':>6} | {'nF':>4} {'full%':>7} {'ddF':>5} | {'OOS%':>7} | {'W1%':>6} {'W2%':>6} {'W3%':>6} | {'worst%':>6}"
    print(hdr)
    for r in top:
        print(f"{r['level']:>3} {r['tp']:>2} {r['sl']:>9} {str(r['max_hold']):>4} {r['universe']:>6} | "
              f"{r['full']['n']:>4} {r['full']['net_geo']:>7.1f} {r['full']['dd']:>5.1f} | "
              f"{r['OOS']['net_geo']:>7.1f} | {r['W1']['net_geo']:>6.1f} {r['W2']['net_geo']:>6.1f} {r['W3']['net_geo']:>6.1f} | "
              f"{r['worst_window']:>6.1f}")

    # --- Paso 3: puerta de volatilidad sobre top-5 ---
    gate_rows = []
    for r in top[:5]:
        sl = {'mode': 'pct', 'v': float(r['sl'][3:])} if r['sl'].startswith('pct') else {'mode': 'atr14', 'mult': 1.5}
        syms = univs[r['universe']]
        du = {s: data[s] for s in syms}
        g = evaluate(du, r['level'], r['tp'], sl, r['max_hold'], gated=True)
        gate_rows.append(dict(cfg=r, ungated=r, gated=g))
        print(f"\nGATE lvl{r['level']} tp{r['tp']} {r['sl']} hold{r['max_hold']} [{r['universe']}]")
        for tag in ('full', 'OOS'):
            print(f"  {tag:>5} ung: n{r[tag]['n']:>4} geo{r[tag]['net_geo']:>7.1f} dd{r[tag]['dd']:>5.1f}   "
                  f"gate: n{g[tag]['n']:>4} geo{g[tag]['net_geo']:>7.1f} dd{g[tag]['dd']:>5.1f}")
        print(f"  worst ung {r['worst_window']:6.1f} -> gate {g['worst_window'] if g['worst_window'] is not None else float('nan'):6.1f}"
              f"   (W {g['W1']['net_geo']:.1f}/{g['W2']['net_geo']:.1f}/{g['W3']['net_geo']:.1f})")

    # --- Paso extra: reduccion de DD (cartera 1/K + SL escalado por vol) sobre top-8 ---
    dd_rows = []
    for r in top[:8]:
        sl0 = {'mode': 'pct', 'v': float(r['sl'][3:])} if r['sl'].startswith('pct') else {'mode': 'atr14', 'mult': 1.5}
        syms = univs[r['universe']]
        du = {s: data[s] for s in syms}
        variants = {}
        for tag, slv, vs in [('ungated_pct', sl0, None), ('vol_scaled_sl', sl0, True)]:
            if not (vs and slv['mode'] != 'pct'):
                pf = portfolio_stats(du, r['level'], r['tp'], slv, r['max_hold'], vol_scale=vs)
                wins_pf = []
                for (y0, y1) in WINDOWS:
                    wd = split_rows(du, y0, y1)
                    wins_pf.append(portfolio_stats(wd, r['level'], r['tp'], slv, r['max_hold'], vol_scale=vs))
                variants[tag] = dict(full=pf, windows=wins_pf,
                                     worst=min(w['net_geo'] for w in wins_pf),
                                     dd_port=max(w['dd_port'] for w in wins_pf))
        dd_rows.append(dict(cfg=r, variants=variants))
        u, v = variants['ungated_pct'], variants.get('vol_scaled_sl')
        line = (f"DDPASS lvl{r['level']} tp{r['tp']} {r['sl']} hold{r['max_hold']} [{r['universe']}] "
                f"port: full ret{u['full']['ret_port']:7.1f} ddP{u['dd_port']:5.1f} worstW{u['worst']:6.1f}")
        if v:
            line += f"  | volSL: full ret{v['full']['ret_port']:7.1f} ddP{v['dd_port']:5.1f} worstW{v['worst']:6.1f}"
        print(line)

    out = dict(
        protocol=dict(commission_per_side=COMM, grid="level{10,15,20} x tp{4,6,8} x sl{pct2,pct3,pct4,atr14x1.5} x hold{10,20,30,None} x univ{all4,spyqqq}",
                      windows=[[y0, y1] for y0, y1 in WINDOWS], criteria="n_full>=300, net_geo>0 en W1/W2/W3, rank por worst-window"),
        results=results, top15=top, gate_comparison=gate_rows, dd_reduction=dd_rows)
    with open(os.path.join(HERE, "cache", "sweep_f.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("\nwrote cache/sweep_f.json")


if __name__ == "__main__":
    main()
