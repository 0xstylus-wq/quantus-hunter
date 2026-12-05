#!/usr/bin/env python3
"""Barrido de sensibilidad parametrica: MESETA vs PICO (Agente quant, estilo Bailey/Lopez de Prado).

Pregunta: las estrategias top post-fix del bundle loteC_familias son mesetas robustas o picos
sobreajustados? Todo se RECALCULA con engine.run_strategy / bb_extra2.run_bb_kind; no se confia
en los numeros del bundle ni en SWEEP_A.md (que es pre-fix de lower_closes estricto).

Familias y ejes barridos:
  rsi2/cutler : level x n_rsi x exit(above_sma / tp_sl) [+ universo SPY/all4]
  dip         : k x filtro(none/sma50/100/200) x exit(sma3..sma50, max_hold, below_sma, tp_sl)
  williams    : periodo %R x umbral sobreventa x exit sma x trend   (runner bb_extra2, real)
  bollinger   : k_buy x n x k_exit x trend                          (runner bb_extra2, real)

Salida: cache/sweep_plateau.json + SWEEP_PLATEAU.md. No toca nada mas.
"""
import itertools
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_strategy, _split, COMMISSION  # noqa: E402
from bb_extra2 import make_fns as mk_bb2, run_bb_kind                # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_JSON = os.path.join(BASE, "cache", "sweep_plateau.json")
ALL4 = ["SPY", "QQQ", "DIA", "IWM"]
MIN_N = 30          # criterio de elegibilidad pedido: n >= 30 (trades completos)


# ---------------------------------------------------------------------------
# agregacion: misma convencion que run_all.summarize / sweep_a.agg
# ---------------------------------------------------------------------------
def agg(per_sym):
    tot_n = sum(m["n"] for m in per_sym.values())
    if not tot_n:
        return dict(n=0, wr=None, net_geo=None, dd=None)
    wr = sum((m["wr"] or 0) * m["n"] for m in per_sym.values()) / tot_n
    prod = 1.0
    for m in per_sym.values():
        prod *= (1 + m["ret_net"] / 100.0)
    geo = (prod ** (1.0 / len(per_sym)) - 1) * 100
    return dict(n=tot_n, wr=round(wr, 1), net_geo=round(geo, 2),
                dd=round(max(m["dd"] for m in per_sym.values()), 1))


def agg_bb2(spec, data):
    """Agregado del runner bb_extra2 (williams/bollinger reales) sobre un universo."""
    per = {}
    for sym in spec["_universe"]:
        if sym not in data:
            continue
        rows = data[sym]
        buy, ex = mk_bb2(spec["kind_bb2"])(rows)
        b = run_bb_kind(rows, buy, ex)
        per[sym] = dict(n=b["n"], wr=b["wr"], ret_net=b["net"])
    tot_n = sum(p["n"] for p in per.values())
    if not tot_n:
        return dict(n=0, wr=None, net_geo=None, dd=None)
    prod = 1.0
    for p in per.values():
        prod *= (1 + p["ret_net"] / 100)
    geo = (prod ** (1.0 / len(per)) - 1) * 100
    return dict(n=tot_n, wr=round(sum((p["wr"] or 0) * p["n"] for p in per.values()) / tot_n, 1),
                net_geo=round(geo, 2), dd=None)


# ---------------------------------------------------------------------------
# grids
# ---------------------------------------------------------------------------
def grid_rsi(level=(5, 10, 15, 20), nrsi=(2, 3), rsi_kind=("wilder", "cutler"),
             uni=("SPY", "all4")):
    """Familia rsi_dip (cubre rsi2 wilder y cutler): level x n_rsi x kind x exit."""
    cfgs = []
    exits = ([dict(kind="above_sma", n=x) for x in (3, 5, 10)] +
             [dict(kind="tp_sl", tp_pct=tp, max_hold_days=mh) for tp in (4, 6, 8) for mh in (20, 30)] +
             [None])
    sls = [("none", None), ("sl2", dict(mode="pct", v=2.0)), ("sl3", dict(mode="pct", v=3.0))]
    for lv, nr, rk, un in itertools.product(level, nrsi, rsi_kind, uni):
        universe = ALL4 if un == "all4" else [un]
        for ex, (sln, slv) in itertools.product(exits, sls):
            # tp_sl sin SL no tiene sentido; above_sma con tp_pct=None tampoco
            if ex is None:
                continue
            if ex["kind"] == "tp_sl" and sln == "none":
                continue
            spec = dict(universe=universe, filter=dict(kind="sma", n=200),
                        setup=dict(kind="rsi_dip", n=nr, level=lv, rsi_kind=rk),
                        entry="next_open", exit=ex, sl=slv, leverage=1)
            params = dict(level=lv, n_rsi=nr, kind=rk, uni=un,
                          exit=("above_sma%d" % ex["n"]) if ex["kind"] == "above_sma"
                               else ("tp%dsl%s_h%d" % (ex["tp_pct"], sln[2:], ex["max_hold_days"])),
                          sl=sln)
            cfgs.append(("rsi_dip", params, spec))
    return cfgs


def grid_rsi_nofilter(level=(5, 10, 15, 20), nrsi=(2,), rsi_kind=("wilder", "cutler"), uni=("all4",)):
    """Igual pero sin filtro SMA200 (variantes web del bundle son nofilter)."""
    cfgs = []
    exits = ([dict(kind="above_sma", n=x) for x in (5, 10)] +
             [dict(kind="tp_sl", tp_pct=tp, max_hold_days=mh) for tp in (6, 8) for mh in (20, 30)])
    sls = [("none", None), ("sl2", dict(mode="pct", v=2.0)), ("sl3", dict(mode="pct", v=3.0))]
    for lv, nr, rk, un in itertools.product(level, nrsi, rsi_kind, uni):
        universe = ALL4 if un == "all4" else [un]
        for ex, (sln, slv) in itertools.product(exits, sls):
            if ex["kind"] == "tp_sl" and sln == "none":
                continue
            spec = dict(universe=universe, filter=None,
                        setup=dict(kind="rsi_dip", n=nr, level=lv, rsi_kind=rk),
                        entry="next_open", exit=ex, sl=slv, leverage=1)
            params = dict(level=lv, n_rsi=nr, kind=rk, uni=un, filt="none",
                          exit=("above_sma%d" % ex["n"]) if ex["kind"] == "above_sma"
                               else ("tp%dsl%s_h%d" % (ex["tp_pct"], sln[2:], ex["max_hold_days"])),
                          sl=sln)
            cfgs.append(("rsi_dip_nf", params, spec))
    return cfgs


def grid_dip(k=(2, 3, 4), filt=("none", "sma50", "sma100", "sma200"), uni=("SPY", "all4")):
    """Familia lower_closes post-fix estricto."""
    cfgs = []
    exits = ([dict(kind="above_sma", n=x) for x in (3, 5, 8, 10, 20, 50)] +
             [dict(kind="below_sma", n=50)])
    sls = [("none", None), ("sl2", dict(mode="pct", v=2.0)), ("sl3", dict(mode="pct", v=3.0))]
    for kk, fn, un in itertools.product(k, filt, uni):
        universe = ALL4 if un == "all4" else [un]
        f = None if fn == "none" else dict(kind="sma", n=int(fn[3:]))
        for ex, (sln, slv) in itertools.product(exits, sls):
            spec = dict(universe=universe, filter=f, setup=dict(kind="lower_closes", k=kk),
                        entry="next_open", exit=ex, sl=slv, leverage=1)
            params = dict(k=kk, filt=fn, uni=un,
                          exit=("above_sma%d" % ex["n"]) if ex["kind"] == "above_sma" else "below_sma50",
                          sl=sln)
            cfgs.append(("dip_lc", params, spec))
    # variantes time-exit y tp_sl del bundle (k x exit fijo)
    for kk in k:
        for un in ("SPY", "all4"):
            universe = ALL4 if un == "all4" else [un]
            for fn in filt:
                f = None if fn == "none" else dict(kind="sma", n=int(fn[3:]))
                spec = dict(universe=universe, filter=f, setup=dict(kind="lower_closes", k=kk),
                            entry="next_open", exit=dict(kind="max_hold", days=5), sl=None, leverage=1)
                cfgs.append(("dip_lc", dict(k=kk, filt=fn, uni=un, exit="hold5", sl="none"), spec))
    return cfgs


def grid_williams(period=(5, 9, 14), thr=(80, 90), exitsma=(3, 5, 10), trend=(True, False)):
    """Williams %R real (runner bb_extra2): periodo x umbral x exit sma x filtro SMA200."""
    cfgs = []
    for p, t, xs, tr in itertools.product(period, thr, exitsma, trend):
        spec = dict(_universe=ALL4, kind_bb2=dict(bb_kind="willr", buy_above=t, exit_sma=xs,
                                                  trend=tr, willr_n=p))
        cfgs.append(("williams", dict(periodo=p, umbral=t, exit_sma=xs, trend=tr), spec))
    return cfgs


def grid_bollinger(n=(10, 20), k_buy=(1.5, 2.0, 2.5), k_exit=(0.0, 2.0), trend=(True, False)):
    """Bollinger mean-reversion real (runner bb_extra2): n x k_buy x k_exit x filtro."""
    cfgs = []
    for nn, kb, ke, tr in itertools.product(n, k_buy, k_exit, trend):
        if ke == 0.0 and not tr:
            pass  # variante del post viral sin trend
        spec = dict(_universe=ALL4, kind_bb2=dict(bb_kind="bollinger", n=nn, k_buy=kb,
                                                  k_exit=ke, trend=tr))
        cfgs.append(("bollinger", dict(n=nn, k_buy=kb, k_exit=ke, trend=tr), spec))
    return cfgs


# ---------------------------------------------------------------------------
def run_cfg(fam, params, spec, data):
    if "kind_bb2" in spec:
        full = agg_bb2(spec, data)
        parts = _split(data, 2016)
        isx = agg_bb2(dict(spec, _universe=[s for s in spec["_universe"]]), parts["IS"])
        oos = agg_bb2(dict(spec, _universe=spec["_universe"]), parts["OOS"])
    else:
        full = agg(run_strategy(spec, data))
        parts = _split(data, 2016)
        isx = agg(run_strategy(spec, parts["IS"]))
        oos = agg(run_strategy(spec, parts["OOS"]))
    return dict(fam=fam, params=params, spec=spec, full=full, insample=isx, outsample=oos)


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def plateau_stats(rows, keyfns=("level", "k", "periodo"), min_n=MIN_N):
    """Estadisticas de meseta sobre configs elegibles (n completo >= min_n)."""
    ok = [r for r in rows if r["full"]["n"] >= min_n]
    out = dict(n_configs=len(rows), n_elegibles=len(ok))
    if not ok:
        return out
    nets = [r["full"]["net_geo"] for r in ok]
    ooss = [r["outsample"]["net_geo"] for r in ok if r["outsample"]["n"] >= min_n // 2]
    pos = sum(1 for x in nets if x > 0) / len(nets) * 100
    out.update(median_full=round(statistics.median(nets), 1), mean_full=round(statistics.mean(nets), 1),
               min_full=round(min(nets), 1), max_full=round(max(nets), 1), pct_pos=round(pos, 1))
    if ooss:
        out.update(median_oos=round(statistics.median(ooss), 1), n_oos=len(ooss),
                   pct_pos_oos=round(sum(1 for x in ooss if x > 0) / len(ooss) * 100, 1))
    # marginales por dimension
    marg = {}
    dims = set()
    for r in ok:
        dims |= set(r["params"].keys())
    for d in sorted(dims):
        vals = {}
        byval = {}
        for r in ok:
            if d not in r["params"]:
                continue
            v = str(r["params"][d])
            byval.setdefault(v, []).append(r)
        for v, rr in byval.items():
            ns = [x["full"]["net_geo"] for x in rr]
            vals[v] = dict(c=len(rr), med=round(statistics.median(ns), 1),
                           mn=round(min(ns), 1), mx=round(max(ns), 1),
                           pct_pos=round(sum(1 for x in ns if x > 0) / len(ns) * 100))
        marg[d] = vals
    out["marginales"] = marg
    return out


def region(rows, pred, label):
    """Meseta a nivel de region: todas las configs dentro de una zona del grid."""
    sel = [r for r in rows if pred(r["params"]) and r["full"]["n"] >= MIN_N]
    if not sel:
        return dict(label=label, c=0)
    nets = [r["full"]["net_geo"] for r in sel]
    dds = [r["full"]["dd"] for r in sel if r["full"]["dd"] is not None]
    ooss = [r["outsample"]["net_geo"] for r in sel if r["outsample"]["n"] >= 15]
    return dict(label=label, c=len(sel), med=round(statistics.median(nets), 1),
                mn=round(min(nets), 1), mx=round(max(nets), 1),
                pct_pos=round(sum(1 for x in nets if x > 0) / len(nets) * 100, 1),
                dd_max=round(max(dds), 1) if dds else None,
                med_oos=round(statistics.median(ooss), 1) if ooss else None,
                pct_pos_oos=round(sum(1 for x in ooss if x > 0) / len(ooss) * 100, 1) if ooss else None)


def main():
    data = load_universe()
    print("datos:", {k: (len(v), v[0]["date"], v[-1]["date"]) for k, v in data.items()})

    grids = [("rsi_dip", grid_rsi()), ("rsi_dip_nf", grid_rsi_nofilter()),
             ("dip_lc", grid_dip()), ("williams", grid_williams()),
             ("bollinger", grid_bollinger())]
    results = {}
    for fam, cfgs in grids:
        print(f"\n=== {fam}: {len(cfgs)} configs ===")
        rows = []
        for i, (f, params, spec) in enumerate(cfgs):
            try:
                r = run_cfg(f, params, spec, data)
            except Exception as e:  # noqa: BLE001
                print("  ERR", params, str(e)[:80])
                continue
            rows.append(r)
            if (i + 1) % 50 == 0:
                print(f"  {i+1}/{len(cfgs)}")
        results[fam] = rows
        ok = [r for r in rows if r["full"]["n"] >= MIN_N]
        nets = sorted(((r["full"]["net_geo"], r) for r in ok), reverse=True, key=lambda x: x[0])
        print(f"  elegibles(n>={MIN_N}): {len(ok)}/{len(rows)}")
        if nets:
            print("  TOP5:", [(round(v, 1), str(r['params'])) for v, r in nets[:5]])
    json.dump(results, open(OUT_JSON + ".tmp", "w"), indent=1, default=str)
    os.replace(OUT_JSON + ".tmp", OUT_JSON)
    print("\nescrito", OUT_JSON)


if __name__ == "__main__":
    main()
