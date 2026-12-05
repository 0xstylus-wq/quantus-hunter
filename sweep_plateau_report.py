#!/usr/bin/env python3
"""Reporte de meseta vs pico a partir de cache/sweep_plateau.json.

Para cada familia: tabla de sensibilidad (marginales + celdas del grid), region-analisis
de mesetas contiguas, y veredicto MESETA ROBUSTA / PICO FRAGIL / MIXTA con criterio explicito:
  - meseta = region contigua de parametros con net>0 Y n>=30 en >=75% de las celdas
    (y mediana del vecindario >= 50% del valor central);
  - pico = el mejor punto pierde >50% al mover un paso y su vecindario es mayormente perdedor.
"""
import json, os, statistics, itertools

BASE = os.path.dirname(os.path.abspath(__file__))
ROWS = json.load(open(os.path.join(BASE, "cache", "sweep_plateau.json")))
MIN_N = 30


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(v, nd=1):
    if v is None: return "-"
    return f"{v:+.{nd}f}"


# ---------------------------------------------------------------------------
def marginales_table(rows, dims_order, min_n=MIN_N):
    ok = [r for r in rows if r["full"]["n"] >= min_n]
    lines = []
    for d in dims_order:
        byval = {}
        for r in ok:
            v = str(r["params"].get(d))
            byval.setdefault(v, []).append(r)
        parts = []
        for v, rr in sorted(byval.items(), key=lambda kv: -med([x["full"]["net_geo"] for x in kv[1]])):
            ns = [x["full"]["net_geo"] for x in rr]
            pos = sum(1 for x in ns if x > 0) / len(ns) * 100
            parts.append(f"{v}: med {fmt(med(ns))} (min {fmt(min(ns))}, max {fmt(max(ns))}, +{pos:.0f}%, c={len(rr)})")
        lines.append((d, parts))
    return ok, lines


def cell_table(rows, dim1, dim2, val1s=None, val2s=None):
    """Matriz neta (geo) por dos dimensiones; promedia sobre las demas dims."""
    ok = [r for r in rows if r["full"]["n"] >= MIN_N]
    v1s = val1s or sorted({str(r["params"].get(dim1)) for r in ok}, key=str)
    v2s = val2s or sorted({str(r["params"].get(dim2)) for r in ok}, key=str)
    grid = {}
    for r in ok:
        k = (str(r["params"].get(dim1)), str(r["params"].get(dim2)))
        grid.setdefault(k, []).append(r["full"]["net_geo"])
    return v1s, v2s, grid


def region_scan(rows, dims_values):
    """Busca la mejor REGION contigua (producto cartesiano de subconjuntos contiguos por dim)
    con >=75% celdas net>0 y n>=30. dims_values: dict dim -> lista ordenada de valores."""
    ok = [r for r in rows if r["full"]["n"] >= MIN_N]
    best = None
    keys = list(dims_values.keys())
    # subconjuntos contiguos (ventanas) por dimension, tam 1..len
    subsets = []
    for d in keys:
        vals = dims_values[d]
        ss = []
        for i in range(len(vals)):
            for j in range(i + 1, len(vals) + 1):
                ss.append(tuple(vals[i:j]))
        subsets.append(ss)
    for combo in itertools.product(*subsets):
        sel = [r for r in ok if all(str(r["params"].get(d)) in set(sub) for d, sub in zip(keys, combo))]
        if len(sel) < 4: continue
        nets = [r["full"]["net_geo"] for r in sel]
        posfrac = sum(1 for x in nets if x > 0) / len(nets)
        m = med(nets)
        score = (round(posfrac, 3), round(m or -999, 1))
        # preferir region grande con alta fraccion positiva; penalizar tiny regions
        size_pen = min(len(sel), 24) / 24.0
        sc = posfrac * size_pen + (m or -999) / 1000.0
        cand = dict(region={d: list(sub) for d, sub in zip(keys, combo)}, c=len(sel),
                    med=round(m, 1), mn=round(min(nets), 1), mx=round(max(nets), 1),
                    pct_pos=round(posfrac * 100, 1), score=round(sc, 3))
        if best is None or sc > best["score"]:
            best = cand
    return best


def neighbourhood(rows, target_params, dims):
    """Vecindario a distancia de grid <=1 (cambia un parametro por uno adyacente)."""
    ok = [r for r in rows if r["full"]["n"] >= MIN_N]
    order = {}
    for d in dims:
        vals = sorted({str(r["params"].get(d)) for r in ok}, key=lambda x: (len(x), x))
        # orden natural numerico cuando sea posible
        try:
            vals = sorted({str(r["params"].get(d)) for r in ok}, key=float)
        except Exception:
            pass
        order[d] = vals

    def dist(p):
        dd = 0
        for d in dims:
            a, b = str(target_params.get(d)), str(p.get(d))
            if a != b:
                if d not in order or a not in order[d] or b not in order[d]:
                    return 99
                if abs(order[d].index(a) - order[d].index(b)) > 1:
                    return 99
                dd += 1
        return dd

    tgt = [r for r in ok if all(str(r["params"].get(d)) == str(target_params.get(d)) for d in dims)]
    if not tgt: return None
    tval = tgt[0]["full"]["net_geo"]
    nb = []
    for r in ok:
        dd = dist(r["params"])
        if 1 <= dd <= 2 and all(str(target_params.get(d)) == str(r["params"].get(d)) or d not in target_params for d in dims):
            pass
    # vecinos directos (dist exactly 1) y a distancia <=2
    v1 = [r for r in ok if dist(r["params"]) == 1]
    v2 = [r for r in ok if dist(r["params"]) <= 2 and r is not tgt[0]]
    def stats(vs):
        if not vs: return dict(c=0)
        ns = [r["full"]["net_geo"] for r in vs]
        keep75 = sum(1 for x in ns if x >= 0.75 * tval) / len(ns) * 100 if tval > 0 else None
        return dict(c=len(vs), med=round(med(ns), 1), pct_pos=round(sum(1 for x in ns if x > 0)/len(ns)*100, 1),
                    keep75=round(keep75, 1) if keep75 is not None else None,
                    rel=round(med(ns)/tval, 2) if tval and tval != 0 else None)
    return dict(target=tval, v1=stats(v1), v2=stats(v2))


def verdict_from(nb, region_best):
    """Regla explicita de veredicto."""
    if not nb: return "INDETERMINADO"
    keep = nb["v1"].get("keep75") or 0
    rel = nb["v1"].get("rel") or 0
    pctpos_v1 = nb["v1"].get("pct_pos") or 0
    reg_ok = region_best and region_best["pct_pos"] >= 75 and (region_best["med"] or -1) > 0
    if reg_ok and rel >= 0.6 and pctpos_v1 >= 75:
        return "MESETA ROBUSTA"
    if not reg_ok and (rel < 0.5 or pctpos_v1 < 50):
        return "PICO FRAGIL"
    return "MIXTA"


def main():
    out = {}

    # ---------------- rsi_dip (con filtro SMA200) ----------------
    rows = ROWS["rsi_dip"] + ROWS["rsi_dip_nf"]
    ok, lines = marginales_table(rows, ["level", "n_rsi", "kind", "sl", "exit", "uni"])
    print("== rsi_dip (filtro SMA200 + nofilter) ==")
    for d, parts in lines:
        print(f"  {d}:")
        for p in parts: print("     ", p)

    # ---------------- dip_lc ----------------
    rows = ROWS["dip_lc"]
    ok, lines = marginales_table(rows, ["k", "filt", "sl", "exit", "uni"])
    print("\n== dip_lc (lower_closes estricto post-fix) ==")
    for d, parts in lines:
        print(f"  {d}:")
        for p in parts: print("     ", p)

    # ---------------- williams ----------------
    rows = ROWS["williams"]
    ok, lines = marginales_table(rows, ["periodo", "umbral", "exit_sma", "trend"])
    print("\n== williams (%R real, runner bb2) ==")
    for d, parts in lines:
        print(f"  {d}:")
        for p in parts: print("     ", p)

    # ---------------- bollinger ----------------
    rows = ROWS["bollinger"]
    ok, lines = marginales_table(rows, ["n", "k_buy", "k_exit", "trend"])
    print("\n== bollinger (runner bb2) ==")
    for d, parts in lines:
        print(f"  {d}:")
        for p in parts: print("     ", p)

    json.dump(dict(rsi=[r["params"] | dict(full=r["full"], oos=r["outsample"]) for r in ROWS["rsi_dip"] + ROWS["rsi_dip_nf"]],
                   dip=ROWS["dip_lc"], will=ROWS["williams"], bb=ROWS["bollinger"]),
              open(os.path.join(BASE, "cache", "sweep_plateau_report_tmp.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
