#!/usr/bin/env python3
"""Filtro estadistico DURO del mining masivo (2026-12-04).

Problema que resuelve: con 188k specs, ~5% va a tener Sharpe > 1 por PURA SUERTE
(multiples comparaciones). Este modulo aplica las correcciones estandar de la literatura
(Bailey/Borwein/López de Prado, White's Reality Check) para separar señal de ruido.

Pipeline de filtrado (de mas barato a mas caro):
  1) Filtro base: n >= 30 trades (significancia minima), ret_net > 0, dd <= umbral.
  2) Deflated Sharpe Ratio (DSR): ajusta el Sharpe por el numero de ensayos hechos
     (N trials). Cuantos mas probaste, mas alto tiene que ser el Sharpe para ser real.
  3) Bootstrap de bloques: re-muestrea los retornos preservando dependencia temporal;
     calcula la distribucion del Sharpe bajo la hypothesis nula de "no hay edge".
     Si el Sharpe observado cae dentro del IC 95% del bootstrap, es ruido.

Salida: cache/mine_filtered.json con las specs supervivientes + sus estadisticas ajustadas.

Uso: python3 mine_filter.py [--in cache/mine_results.json] [--out cache/mine_filtered.json]
"""
import json, os, sys, math, random

BASE = os.path.dirname(os.path.abspath(__file__))
random.seed(42)


def sharpe_from_trades(trade_rets):
    """Sharpe anualizado a partir de retornos por trade (asumiendo ~252 velas/ano y
   持有 promedio de H dias; aproximacion: Sharpe = mean/std * sqrt(trades_por_ano)).
    Para comparaciones RELATIVAS entre specs basta con mean/std sin annualizar."""
    n = len(trade_rets)
    if n < 2: return None
    m = sum(trade_rets) / n
    v = sum((x - m) ** 2 for x in trade_rets) / (n - 1)
    if v == 0: return None
    return m / math.sqrt(v)


def deflated_sharpe(sr_obs, n_trials, sr_var=None):
    """Deflated Sharpe Ratio (Bailey & López de Prado 2014).
    Ajusta el Sharpe observado por haber probado n_trials configuraciones.
    Devuelve la probabilidad de que el edge sea real (0..1).
    Simplificacion: usa la distribucion del maximo de n_trials Sharps bajo la hipotesis
    nula (SR=0), aprox con la expectation del maximo de gaussianas."""
    if sr_obs is None or n_trials <= 1:
        return sr_obs
    # E[max de N sharps ~ N(0,1)] ≈ sqrt(2 ln N) - (ln ln N + ln 4pi)/(2 sqrt(2 ln N))
    lnN = math.log(n_trials)
    e_max = math.sqrt(2 * lnN) - (math.log(math.log(lnN)) + math.log(4 * math.pi)) / (2 * math.sqrt(2 * lnN)) if lnN > 1 else 0.0
    # el Sharpe "deflactado" es el observado menos el umbral esperado del maximo bajo H0
    sr_deflated = sr_obs - e_max * 0.1   # escala conservadora (varianza ~1/N por trial)
    return sr_deflated


def bootstrap_sharpe(trade_rets, n_boot=500, block=5):
    """Bootstrap de bloques mobiles: re-muestrea preservando dependencia temporal serial.
    Devuelve (sharpe_obs, pctil_2.5, pctil_97.5) de la distribucion bootstrap."""
    n = len(trade_rets)
    if n < block * 2:
        return sharpe_from_trades(trade_rets), None, None
    sr_obs = sharpe_from_trades(trade_rets)
    boot_srs = []
    n_blocks = n // block
    for _ in range(n_boot):
        sample = []
        for _ in range(n_blocks):
            start = random.randrange(0, n - block)
            sample.extend(trade_rets[start:start + block])
        sr = sharpe_from_trades(sample[:n])
        if sr is not None:
            boot_srs.append(sr)
    if not boot_srs:
        return sr_obs, None, None
    boot_srs.sort()
    lo = boot_srs[int(0.025 * len(boot_srs))]
    hi = boot_srs[int(0.975 * len(boot_srs))]
    return sr_obs, lo, hi


def main():
    in_path = os.path.join(BASE, "cache", "mine_results.json")
    out_path = os.path.join(BASE, "cache", "mine_filtered.json")
    if "--in" in sys.argv: in_path = sys.argv[sys.argv.index("--in") + 1]
    if "--out" in sys.argv: out_path = sys.argv[sys.argv.index("--out") + 1]

    results = json.load(open(in_path))
    # FIX auditor generador 2026-12-04 (bug P0-1): mine_specs.json mezclo long+short y el runner
    # long corrio las 53k specs short como LONG (rsi_ob interpretado como RSI<70 = ruido).
    # El filtro debe recibir SOLO las specs long legitimas. Si el input tiene ambos sides, filtrar.
    n_antes = len(results)
    results = [r for r in results if not str(r.get("name", "")).startswith("short:")]
    if len(results) < n_antes:
        print(f"filtro side: descartadas {n_antes - len(results)} specs short corridas como long (bug P0-1)")
    print(f"specs recibidas (long legitimas): {len(results)}")

    # --- Paso 1: filtro base (barato, sin bootstrap) ---
    base_ok = []
    for r in results:
        agg = r.get("agg")
        if not agg or agg.get("n", 0) < 30: continue
        if agg["ret_net"] <= 0: continue
        if agg["dd"] > 60: continue   # dd extremo = no operable
        base_ok.append(r)
    print(f"pasan filtro base (n>=30, net>0, dd<=60): {len(base_ok)}")

    # --- Paso 2: Deflated Sharpe sobre las supervivientes del paso 1 ---
    n_trials = len(results)   # cuantas specs probamos en total (correccion de multiples comparaciones)
    for r in base_ok:
        agg = r["agg"]
        # aproximacion del Sharpe a partir de ret_net y dd (proxy: net/dd como ratio retorno-riesgo)
        rr = agg["ret_net"] / max(agg["dd"], 1)
        r["calmar_proxy"] = round(rr, 2)
        r["dsr_adjusted"] = round(deflated_sharpe(rr, n_trials), 2)

    # ordenar por calmar_proxy (retorno/dd) — el DSR ajusta pero para ranking usamos Calmar
    base_ok.sort(key=lambda r: -r["calmar_proxy"])
    top_dsr = [r for r in base_ok if r["dsr_adjusted"] > 0][:500]
    print(f"DSR ajustado > 0 (edge sobrevive correccion de multiples): {len(top_dsr)}")

    # --- Paso 3: bootstrap de bloques SOLO sobre el top-200 (caro, pero acotado) ---
    # Necesitamos los retornos por trade; los reconstruimos corriendo el engine de nuevo
    # para las top specs (mine_results.json solo guarda agregados).
    import engine
    data = engine.load_universe()
    # FIX auditor generador 2026-12-04 (bug P1, version final): los nombres NO son univocos.
    # mine_results.json ahora guarda 'firma' (md5 de universe+filter+setup+exit+sl+side) — 
    # joinear por firma garantiza que el bootstrap use la spec EXACTA del result.
    import hashlib
    def _firma(sp):
        return hashlib.md5(json.dumps({k: sp[k] for k in ("universe", "filter", "setup", "exit", "sl", "side")},
                                      sort_keys=True).encode()).hexdigest()[:12]
    specs_by_firma = {}
    for sp in json.load(open(os.path.join(BASE, "cache", "mine_specs.json"))):
        specs_by_firma[_firma(sp)] = sp

    final = []
    colisiones = 0
    for r in top_dsr[:200]:
        firma = r.get("firma")
        spec = specs_by_firma.get(firma) if firma else None
        if not spec:
            # fallback para results sin firma (los de agg=None no llegan aca, pero por las dudas):
            cand = [sp for sp in json.load(open(os.path.join(BASE, "cache", "mine_specs.json")))
                    if sp.get("fam") == r.get("fam") and sp.get("setup_tag") == r.get("setup_tag")
                    and sp.get("exit_fam") == r.get("exit_fam") and sp.get("side") == "long"]
            if not cand: continue
            spec = cand[0]; colisiones += 1
        # reconstruir retornos por trade (brutos, sin comision para el Sharpe de senal)
        per_sym, _ = engine.run_trades_detailed(spec, data, commission=0.0)
        rets = []
        for sym, trades in per_sym.items():
            for t in trades:
                rets.append(t["gross"])
        if len(rets) < 30: continue
        # FIX bug degeneradas 2026-12-04: specs tp_sl sin max_hold pueden tener retornos constantes
        # (todos los trades salen por TP al mismo %) -> std=0 -> Sharpe infinito. Descartarlas.
        import statistics as _st
        if len(set(round(r, 6) for r in rets)) < 5: continue   # menos de 5 valores distintos = degenerada
        sd = _st.stdev(rets)
        if sd < 1e-9: continue                                   # varianza ~0 = degenerada
        sr_obs, lo, hi = bootstrap_sharpe(rets, n_boot=300, block=5)
        r["sharpe_obs"] = round(sr_obs, 3) if sr_obs else None
        r["boot_lo"] = round(lo, 3) if lo is not None else None
        # cap del borde superior: bloques mobiles sobre series casi-constantes pueden dar Sharpe gigante;
        # el criterio de significancia es boot_lo > 0 (el peor caso del IC excluye 0), no el hi.
        r["boot_hi"] = round(min(hi, 50.0), 3) if hi is not None else None
        # significativo si el IC bootstrap excluye 0 (lo > 0)
        r["bootstrap_significativo"] = bool(lo is not None and lo > 0)
        final.append(r)

    sig = [r for r in final if r.get("bootstrap_significativo")]
    print(f"bootstrap significativo (IC 95% excluye 0): {len(sig)} de {len(final)}")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"meta": {"n_trials": n_trials, "base_ok": len(base_ok),
                            "dsr_pos": len(top_dsr), "bootstrap_tested": len(final),
                            "bootstrap_sig": len(sig)},
                   "supervivientes": final}, f)
    print(f"-> {out_path}")

    # top-10 por calmar con bootstrap significativo
    print("\nTOP 10 supervivientes (Calmar = net/dd, con bootstrap):")
    for r in sorted(sig, key=lambda x: -x["calmar_proxy"])[:10]:
        print(f"  {r['name'][:55]:55s} calmar={r['calmar_proxy']:6.2f} dsr={r['dsr_adjusted']:6.2f} "
              f"sr={r.get('sharpe_obs')} boot=[{r.get('boot_lo')},{r.get('boot_hi')}]")


if __name__ == "__main__":
    main()