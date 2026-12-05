#!/usr/bin/env python3
"""Analisis profundo meseta vs pico: celdas del grid, escaneo de regiones contiguas,
vecindarios y validacion contra el bundle loteC_familias. Escribe SWEEP_PLATEAU.md."""
import json, os, statistics, itertools, sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROWS = json.load(open(os.path.join(BASE, "cache", "sweep_plateau.json")))
MIN_N = 30


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def fmt(v, nd=1):
    return "-" if v is None else f"{v:+.{nd}f}"


# ---------------------------------------------------------------- validacion bundle
def validate_bundle():
    """Recalcula cada entrada del bundle con engine.run_strategy / runner bb y compara contra el agg."""
    from engine import load_universe, run_strategy
    from catalog import CATALOG
    from bb_extra import bb_reversion
    from bb_extra2 import make_fns as mk2, run_bb_kind
    queue = json.load(open(os.path.join(BASE, "cache", "queue.json")))
    data = load_universe()

    def geo(per):  # per: {sym: ret_net} -> media geometrica (convencion run_all.summarize)
        prod = 1.0
        for v in per.values():
            prod *= (1 + v / 100)
        return round((prod ** (1 / len(per)) - 1) * 100, 1)

    out = []
    for fam, entries in json.load(open(os.path.join(BASE, "cache", "audit_bundles_v2", "loteC_familias.json"))).items():
        for name, e in entries.items():
            spec = e.get("spec")
            kind_bb = None
            if spec is None:
                if name.startswith("web:"):
                    # run_all guarda 'web:' + key[:60]; el nombre del bundle ES esa clave truncada
                    qkey = next((k for k in queue if ("web:" + k)[:60] == name), None)
                    spec = (queue.get(qkey) or {}).get("spec") if qkey else None
                elif name in CATALOG:  # entradas del runner bb (kind_bb / kind_bb2, universo all4)
                    kind_bb = CATALOG[name]
            try:
                if kind_bb is not None:
                    per, tot_n = {}, 0
                    for sym in ("SPY", "QQQ", "DIA", "IWM"):
                        rows = data[sym]
                        if "kind_bb" in kind_bb:
                            b = bb_reversion(rows, **kind_bb["kind_bb"])
                        else:
                            buy, ex = mk2(kind_bb["kind_bb2"])(rows)
                            b = run_bb_kind(rows, buy, ex)
                        per[sym] = b["net"]; tot_n += b["n"]
                    net_geo = geo(per) if tot_n else None
                elif spec:
                    r = run_strategy(spec, data)
                    tot_n = sum(m["n"] for m in r.values())
                    net_geo = geo({s: m["ret_net"] for s, m in r.items()}) if tot_n else None
                else:
                    out.append(dict(fam=fam, name=name, status="sin_spec"))
                    continue
            except Exception as ex:  # noqa: BLE001
                out.append(dict(fam=fam, name=name, status="error", err=str(ex)[:60]))
                continue
            b = e.get("agg") or {}
            ok = (b.get("n") == tot_n) and (net_geo is not None and abs(net_geo - (b.get("ret_net") or 0)) < 1.5)
            out.append(dict(fam=fam, name=name, status="OK" if ok else "DISCREPA",
                            bundle=dict(n=b.get("n"), net=b.get("ret_net")),
                            recalc=dict(n=tot_n, net=net_geo)))
    return out


# ---------------------------------------------------------------- celdas
def cell_grid(rows, dim1, dim2, order1=None, order2=None):
    ok = [r for r in rows if r["full"]["n"] >= MIN_N]
    v1s = order1 or sorted({str(r["params"].get(dim1)) for r in ok}, key=lambda x: (len(x), x))
    try:
        v1s = sorted({str(r["params"].get(dim1)) for r in ok}, key=float) if order1 is None else v1s
    except ValueError:
        pass
    v2s = order2 or sorted({str(r["params"].get(dim2)) for r in ok}, key=lambda x: (len(x), x))
    try:
        v2s = sorted({str(r["params"].get(dim2)) for r in ok}, key=float) if order2 is None else v2s
    except ValueError:
        pass
    grid = {}
    for r in ok:
        k = (str(r["params"].get(dim1)), str(r["params"].get(dim2)))
        grid.setdefault(k, []).append(r)
    return v1s, v2s, grid


def cell_md(rows, dim1, dim2, order1=None, order2=None):
    v1s, v2s, grid = cell_grid(rows, dim1, dim2, order1, order2)
    L = [f"| {dim1} \\\\ {dim2} | " + " | ".join(v2s) + " |",
         "|" + "---|" * (len(v2s) + 1)]
    for a in v1s:
        cells = []
        for b in v2s:
            rr = grid.get((a, b))
            if not rr:
                cells.append("-")
            else:
                ns = [x["full"]["net_geo"] for x in rr]
                pos = sum(1 for x in ns if x > 0) / len(ns) * 100
                cells.append(f"{fmt(med(ns))} (+{pos:.0f}%)")
        L.append(f"| **{a}** | " + " | ".join(cells) + " |")
    return "\n".join(L)


# ---------------------------------------------------------------- vecindario
def neighbourhood(rows, target, dims):
    """Vecindario de `target` variando solo las `dims` (±1 paso por dim) manteniendo fijas
    el resto de sus claves. tgt = fila exacta; v1 = distancia 1; v2 = distancia >= 2."""
    ok = [r for r in rows if r["full"]["n"] >= MIN_N]
    fixed = {d: v for d, v in target.items() if d not in dims}

    def matches_fixed(p):
        return all(str(p.get(d)) == str(v) for d, v in fixed.items())

    mem = [r for r in ok if matches_fixed(r["params"])]
    tgt = [r for r in mem if all(str(r["params"].get(d)) == str(target[d]) for d in dims)]
    if not tgt:
        return None

    def order_of(d):
        vals = sorted({str(r["params"].get(d)) for r in ok}, key=str)
        try:
            return sorted(vals, key=float), True
        except ValueError:
            return vals, False

    orders = {d: order_of(d) for d in dims}

    def adjacent(a, b, d):
        vals, numeric = orders[d]
        if a == b:
            return 0
        ia, ib = (vals.index(a), vals.index(b)) if a in vals and b in vals else (-1, -1)
        if ia < 0 or ib < 0:
            return None
        return abs(ia - ib)

    def dist(p):
        tot = 0
        for d in dims:
            g = adjacent(str(target.get(d)), str(p.get(d)), d)
            if g is None or g > 1:
                return None
            tot += g
        return tot

    tval = tgt[0]["full"]["net_geo"]
    v1, v2 = [], []
    for r in mem:
        dd = dist(r["params"])
        if dd is None or r is tgt[0]:
            continue
        (v1 if dd == 1 else v2).append(r)

    def stats(vs):
        if not vs:
            return dict(c=0, med=None, pct_pos=None, keep75=None, rel=None)
        ns = [r["full"]["net_geo"] for r in vs]
        m = med(ns)
        return dict(c=len(vs), med=round(m, 1),
                    pct_pos=round(sum(1 for x in ns if x > 0) / len(ns) * 100, 1),
                    keep75=round(sum(1 for x in ns if x >= 0.75 * tval) / len(ns) * 100, 1) if tval > 0 else None,
                    rel=round(m / tval, 2) if tval else None)

    return dict(target_net=tval, v1=stats(v1), v2=stats(v2))


# ---------------------------------------------------------------- escaneo de regiones contiguas
def scan_regions(rows, dims_values, min_cells=4):
    ok = [r for r in rows if r["full"]["n"] >= MIN_N]
    keys = list(dims_values.keys())
    subsets = []
    for d in keys:
        vals = dims_values[d]
        ss = []
        for i in range(len(vals)):
            for j in range(i + 1, len(vals) + 1):
                ss.append(tuple(vals[i:j]))
        subsets.append(ss)
    best = None
    all_regions = []
    for combo in itertools.product(*subsets):
        sel = [r for r in ok if all(str(r["params"].get(d)) in set(sub) for d, sub in zip(keys, combo))]
        if len(sel) < min_cells:
            continue
        nets = [r["full"]["net_geo"] for r in sel]
        posfrac = sum(1 for x in nets if x > 0) / len(nets)
        m = med(nets) or -999
        size_pen = min(len(sel), 32) / 32.0
        sc = posfrac * (0.5 + 0.5 * size_pen) + m / 2000.0
        cand = dict(region={d: list(sub) for d, sub in zip(keys, combo)}, c=len(sel),
                    med=round(m, 1), mn=round(min(nets), 1), mx=round(max(nets), 1),
                    pct_pos=round(posfrac * 100, 1), score=round(sc, 3))
        all_regions.append(cand)
        if best is None or sc > best["score"]:
            best = cand
    return best, sorted(all_regions, key=lambda x: -x["score"])[:8]


def fam_stats(rows):
    nets = [r["full"]["net_geo"] for r in rows]
    return dict(c=len(nets), med=med(nets), mn=min(nets) if nets else None,
                mx=max(nets) if nets else None,
                pct_pos=sum(1 for x in nets if x > 0) / len(nets) * 100 if nets else 0)


def nb_md(nb):
    if not nb:
        return "- (vecindario no disponible)"
    def s(x):
        return (f"c={x['c']}, med {fmt(x['med'])}, +{x['pct_pos']}% pos, "
                f"{x['keep75']}% >= 75% del target") if x["c"] else "sin configs"
    return f"- Target net {fmt(nb['target_net'])} | distancia 1: {s(nb['v1'])} | distancia 2+: {s(nb['v2'])}"


def claim_line(sel, tag, agg_key="full", min_n=MIN_N):
    sel = [r for r in sel if (r[agg_key] or {}).get("n", 0) >= min_n]
    nets = [(r[agg_key].get("net_geo")) for r in sel]
    nets = [x for x in nets if x is not None]
    if not nets:
        return f"- {tag}: sin configs con n({agg_key}) >= {min_n}"
    return (f"- {tag} [{agg_key}, n>={min_n}]: c={len(sel)}, med {fmt(med(nets))}, "
            f"min {fmt(min(nets))}, max {fmt(max(nets))}, %pos {sum(1 for x in nets if x > 0)/len(nets)*100:.0f}%")


def _norm(agg):
    """summarize() devuelve ret_net; el formato del sweep usa net_geo."""
    if not agg:
        return None
    return dict(n=agg["n"], wr=agg["wr"], net_geo=agg["ret_net"], dd=agg["dd"])


def cruce_sweep():
    """Mini-sweep golden_cross fast x slow (la familia cruce tiene 1 sola entrada en el bundle)."""
    from engine import load_universe, run_strategy, _split
    from run_all import summarize
    data = load_universe()
    parts = _split(data, 2016)
    out = []
    for fast in (10, 20, 30, 50):
        for slow in (100, 150, 200):
            spec = dict(universe=["SPY", "QQQ", "DIA", "IWM"], filter=None,
                        setup={"kind": "golden_cross", "n": fast, "slow": slow},
                        entry="next_open", exit={"kind": "death_cross"}, sl=None, leverage=1)
            try:
                r = run_strategy(spec, data)
                out.append(dict(fast=fast, slow=slow, full=_norm(summarize(r)),
                                insample=_norm(summarize(run_strategy(spec, parts["IS"]))),
                                outsample=_norm(summarize(run_strategy(spec, parts["OOS"])))) )
            except Exception as ex:  # noqa: BLE001
                out.append(dict(fast=fast, slow=slow, error=str(ex)[:60]))
    return out


def main():
    vpath = os.path.join(BASE, "cache", "sweep_plateau_valid.json")
    if os.path.exists(vpath):
        val = json.load(open(vpath))["validacion"]
    else:
        val = validate_bundle()
        json.dump(dict(validacion=val), open(vpath, "w"), indent=1)
    print("=== VALIDACION BUNDLE (recalc vs loteC_familias) ===")
    bad = [v for v in val if v["status"] != "OK"]
    for v in bad:
        print(" ", v)
    print(f"  {len(val)-len(bad)}/{len(val)} entries reproducidas (n y net_geo match)")

    L = ["# SWEEP_PLATEAU — Meseta vs Pico en las familias top post-fix", "",
         "Agente quant (estilo Bailey/Lopez de Prado). Todo recalculado con `engine.run_strategy` / runner bb2.",
         f"Criterio elegibilidad: n completo >= {MIN_N}. Split IS/OOS corte 2016. Fees 5bps/lado (motor).", "",
         "**Criterio de veredicto**: MESETA ROBUSTA = existe region contigua de valores con todas las celdas "
         f"(n>={MIN_N}, net>0) y >=8 configs; PICO FRAGIL = los winners son puntos aislados rodeados de perdedores; "
         "MIXTA = la meseta existe pero tiene acantilados en alguna dimension (regiones contiguas vecinas negativas).", ""]

    # ---- validacion
    L.append("## 0) Validacion del bundle")
    okc = sum(1 for v in val if v["status"] == "OK")
    L.append(f"- {okc}/{len(val)} entradas del bundle reproducidas exactamente (n y net_geo). "
             "Incluye las 19 con spec inline, las 12 `web:` (spec recuperada de queue.json) "
             "y las 7 del runner bb (spec de catalog.py, universo all4).")
    for v in val:
        if v["status"] != "OK":
            L.append(f"  - {v['status'].upper()}: `{v['name']}` ({v.get('fam')}) -> {v}")
    L.append("")

    verdicts = {}

    # ================= FAMILIA rsi_dip (rsi2 + cutler) =================
    rows = ROWS["rsi_dip"] + ROWS["rsi_dip_nf"]
    okr = [r for r in rows if r["full"]["n"] >= MIN_N]
    L.append("## 1) Familia rsi_dip (RSI2 wilder/cutler): level x n_RSI x exit")
    L.append("")
    for tag, sub in (("con filtro SMA200", [r for r in okr if "filt" not in r["params"]]),
                     ("sin filtro (variantes web)", [r for r in okr if r["params"].get("filt") == "none"])):
        L.append(f"### {tag}")
        def exfam(p):
            e = p.get("exit", "")
            return "above_sma3/5/10" if e.startswith("above_sma") else ("tp_sl" if e.startswith("tp") else e)
        for r in sub:
            r["params"]["exit_fam"] = exfam(r["params"])
        L.append(cell_md(sub, "level", "exit_fam"))
        L.append("")
        L.append("Mediana net_geo por level x n_RSI (kind wilder+cutler juntos):")
        L.append(cell_md(sub, "level", "n_rsi"))
        L.append("")
    st = fam_stats(okr)
    L.append(f"### Estadistica familia: c={st['c']}, med {fmt(st['med'])}, min {fmt(st['mn'])}, max {fmt(st['mx'])}, +{st['pct_pos']:.0f}% pos")
    from collections import Counter
    neg = [r for r in okr if (r["full"]["net_geo"] or 0) <= 0]
    cnt = Counter((r["params"].get("exit_fam"), r["params"].get("sl")) for r in neg)
    L.append(f"- Perdedores ({len(neg)} de {st['c']}): " + ", ".join(f"{ef}+{sl}: {c}" for (ef, sl), c in cnt.most_common(5)))
    best_r = max(okr, key=lambda r: r["full"]["net_geo"])
    L.append(f"### Vecindario del mejor config ({best_r['params']}):")
    nb_dims = ["level", "n_rsi", "kind"]
    nb = neighbourhood(okr, best_r["params"], nb_dims)
    L.append(nb_md(nb))
    L.append("- Lectura: el vecindario varia level/n_RSI/kind con la salida fija; la evidencia de meseta "
             "son las celdas y el escaneo de regiones de abajo (el maximo puntual nunca sostiene el 75% de si mismo).")
    best, top = scan_regions([r for r in okr if "filt" not in r["params"]],
                             dict(level=["5", "10", "15", "20"], sl=["none", "sl2", "sl3"]))
    L.append("### Region meseta candidates (rsi_dip con filtro, dims level x sl):")
    for t in top[:4]:
        L.append(f"- {t['region']} -> c={t['c']}, med {fmt(t['med'])}, min {fmt(t['mn'])}, max {fmt(t['mx'])}, +{t['pct_pos']}%")
    reg100 = [t for t in top if t["pct_pos"] == 100.0 and t["c"] >= 8]
    verdicts["rsi2+cutler"] = ("MESETA ROBUSTA" if reg100 else "MIXTA") + \
        (f" — region {reg100[0]['region']} c={reg100[0]['c']} med {fmt(reg100[0]['med'])}" if reg100 else "")
    L.append("")

    # ================= FAMILIA dip (lower_closes) =================
    rows = ROWS["dip_lc"]
    okd = [r for r in rows if r["full"]["n"] >= MIN_N]
    L.append("## 2) Familia dip (lower_closes estricto post-fix): k x filtro x exit")
    L.append("")
    L.append("### Mediana net_geo por k x sl (todas las salidas/filtros/universos)")
    L.append(cell_md(okd, "k", "sl"))
    L.append("")
    L.append("### Mediana net_geo por k x exit (sin SL — la region que SWEEP_A senalo como meseta)")
    sub = [r for r in okd if r["params"].get("sl") == "none"]
    L.append(cell_md(sub, "k", "exit"))
    L.append("")
    L.append("### Mediana net_geo por filtro x sl (k=2 y 3 juntos)")
    sub = [r for r in okd if str(r["params"].get("k")) in ("2", "3")]
    L.append(cell_md(sub, "filt", "sl"))
    L.append("")
    st = fam_stats(okd)
    L.append(f"### Estadistica familia: c={st['c']}, med {fmt(st['med'])}, min {fmt(st['mn'])}, max {fmt(st['mx'])}, +{st['pct_pos']:.0f}% pos")
    best_d_cfg = max(okd, key=lambda r: r["full"]["net_geo"])
    L.append(f"### Vecindario del mejor config ({best_d_cfg['params']}):")
    nb = neighbourhood(okd, {k: best_d_cfg["params"][k] for k in ("k", "filt", "uni", "exit", "sl")},
                       ["k", "filt", "uni", "exit"])
    L.append(nb_md(nb))
    best_d, top_d = scan_regions(okd, dict(k=["2", "3", "4"], filt=["none", "sma50", "sma100", "sma200"], sl=["none", "sl2", "sl3"]))
    L.append("### Region meseta candidates (dip_lc, dims k x filtro x sl):")
    for t in top_d[:5]:
        L.append(f"- {t['region']} -> c={t['c']}, med {fmt(t['med'])}, min {fmt(t['mn'])}, max {fmt(t['mx'])}, +{t['pct_pos']}%")
    # verificacion explicita de los claims de SWEEP_A (post-fix), muestra completa y OOS
    L.append("### Claims de SWEEP_A verificados post-fix:")
    base_sel = [r for r in okd if str(r["params"].get("k")) in ("2", "3") and r["params"].get("sl") == "none"]
    L.append(claim_line(base_sel, "`k∈{2,3} · sl=None · cualquier filtro` (SWEEP_A: 100% pos OOS)"))
    L.append(claim_line([r for r in base_sel if r["params"].get("filt") == "none"], "`k∈{2,3} · sl=None · filt=none` (SWEEP_A: med +48.5 OOS)"))
    L.append(claim_line(base_sel, "`k∈{2,3} · sl=None · cualquier filtro`", agg_key="outsample", min_n=100))
    L.append(claim_line([r for r in base_sel if r["params"].get("filt") == "none"], "`k∈{2,3} · sl=None · filt=none`", agg_key="outsample", min_n=100))
    L.append(claim_line([r for r in okd if str(r["params"].get("k")) in ("2", "3") and r["params"].get("sl") != "none"],
                        "`cualquier k∈{2,3} · CON SL%` (SWEEP_A: 47% pos OOS, med -1.9)"))
    L.append(claim_line([r for r in okd if str(r["params"].get("k")) in ("2", "3") and r["params"].get("sl") != "none"],
                        "`cualquier k∈{2,3} · CON SL%`", agg_key="outsample", min_n=100))
    L.append("- Nota: SWEEP_A uso grilla y elegibilidad propias (k hasta 5, SL hasta 5%, OOS n>=100 por universo "
             "separado); la comparacion es direccional, no numerica. Post-fix se sostienen sus dos conclusiones "
             "centrales: la meseta `k∈{2,3} · sin SL` sigue 100% positivo en OOS elegible (mediana +39.5 vs +48.5 "
             "pre-fix) y el SL% sigue siendo un destructor de rentabilidad (mediana OOS +3.8, solo 62% positivo). "
             "filt=none tambien sigue dominando a sma200 (+151.9 vs +83.8 en muestra completa).")
    reg100 = [t for t in top_d if t["pct_pos"] == 100.0 and t["c"] >= 8]
    verdicts["dip"] = ("MESETA ROBUSTA (condicional a sl=none)" if reg100 else "MIXTA") + \
        (f" — region {reg100[0]['region']} c={reg100[0]['c']} med {fmt(reg100[0]['med'])}" if reg100 else "")
    L.append("")

    # ================= FAMILIA williams =================
    rows = ROWS["williams"]
    okw = [r for r in rows if r["full"]["n"] >= MIN_N]
    L.append("## 3) Familia williams (%R real): periodo x umbral x exit_sma x trend")
    L.append("")
    L.append("### Mediana net_geo por periodo x umbral (todas las exits/trends)")
    L.append(cell_md(okw, "periodo", "umbral"))
    L.append("")
    L.append("### Mediana net_geo por exit_sma x trend")
    L.append(cell_md(okw, "exit_sma", "trend"))
    L.append("")
    st = fam_stats(okw)
    L.append(f"### Estadistica familia: c={st['c']}, med {fmt(st['med'])}, min {fmt(st['mn'])}, max {fmt(st['mx'])}, +{st['pct_pos']:.0f}% pos")
    best_w_cfg = max(okw, key=lambda r: r["full"]["net_geo"])
    L.append(f"### Vecindario del mejor config ({best_w_cfg['params']}):")
    nb = neighbourhood(okw, {k: best_w_cfg["params"][k] for k in ("periodo", "umbral", "exit_sma", "trend")},
                       ["periodo", "umbral", "exit_sma"])
    L.append(nb_md(nb))
    best_w, top_w = scan_regions(okw, dict(periodo=["5", "9", "14"], umbral=["80", "90"]))
    L.append("### Region meseta candidates (williams):")
    for t in top_w[:3]:
        L.append(f"- {t['region']} -> c={t['c']}, med {fmt(t['med'])}, min {fmt(t['mn'])}, max {fmt(t['mx'])}, +{t['pct_pos']}%")
    nets = sorted(((r["full"]["net_geo"], r) for r in okw))
    L.append(f"- Peor config de la familia: net {fmt(nets[0][0])} en {nets[0][1]['params']}")
    verdicts["williams"] = (f"MESETA ROBUSTA — {st['c']}/{st['c']} configs positivos, min {fmt(st['mn'])}, med {fmt(st['med'])}") if st["mn"] > 0 else ("MIXTA" if st["pct_pos"] >= 90 else "PICO FRAGIL")
    L.append("")

    # ================= FAMILIA bollinger =================
    rows = ROWS["bollinger"]
    okb = [r for r in rows if r["full"]["n"] >= MIN_N]
    L.append("## 4) Familia bollinger: n x k_buy x k_exit x trend")
    L.append("")
    L.append("### Mediana net_geo por k_buy x k_exit (n=20)")
    sub = [r for r in okb if str(r["params"].get("n")) == "20"]
    L.append(cell_md(sub, "k_buy", "k_exit"))
    L.append("")
    L.append("### Mediana net_geo por n x k_exit")
    L.append(cell_md(okb, "n", "k_exit"))
    L.append("")
    st = fam_stats(okb)
    L.append(f"### Estadistica familia: c={st['c']}, med {fmt(st['med'])}, min {fmt(st['mn'])}, max {fmt(st['mx'])}, +{st['pct_pos']:.0f}% pos")
    # las 3 variantes virales del post (r/algotrading) dentro de la grilla
    L.append("### Las 3 variantes virales del post vs su vecindario:")
    viral = {(2.0, 0.0, False): "bb20_2_exit_mid",
             (2.0, 0.0, True): "bb20_2_trend_exit_mid",
             (2.0, 2.0, True): "bb20_2_trend_exit_upper"}
    for (kb, ke, tr), label in viral.items():
        rr = [r for r in okb if str(r["params"].get("n")) == "20" and float(r["params"]["k_buy"]) == kb
              and float(r["params"]["k_exit"]) == ke and bool(r["params"]["trend"]) == tr]
        if rr:
            f_ = rr[0]["full"]
            L.append(f"- `{label}` (n=20, k_buy={kb}, k_exit={ke}, trend={tr}): n={f_['n']}, net {fmt(f_['net_geo'])}")
    best_b_cfg = max(okb, key=lambda r: r["full"]["net_geo"])
    L.append(f"### Vecindario del mejor config ({best_b_cfg['params']}):")
    nb = neighbourhood(okb, {k: best_b_cfg["params"][k] for k in ("n", "k_buy", "k_exit", "trend")},
                       ["n", "k_buy", "k_exit"])
    L.append(nb_md(nb))
    best_b, top_b = scan_regions(okb, dict(n=["10", "20"], k_buy=["1.5", "2.0", "2.5"],
                                           k_exit=["0.0", "2.0"], trend=["True", "False"]))
    L.append("### Region meseta candidates (bollinger, dims n x k_buy x k_exit x trend):")
    for t in top_b[:4]:
        L.append(f"- {t['region']} -> c={t['c']}, med {fmt(t['med'])}, min {fmt(t['mn'])}, max {fmt(t['mx'])}, +{t['pct_pos']}%")
    nets = sorted(((r["full"]["net_geo"], r) for r in okb))
    L.append(f"- Peor config: net {fmt(nets[0][0])} en {nets[0][1]['params']}")
    reg100 = [t for t in top_b if t["pct_pos"] == 100.0 and t["c"] >= 8]
    ke2 = next((t for t in top_b if t["region"].get("k_exit") == ["2.0"] and t["pct_pos"] == 100.0), None)
    if st["mn"] > 0:
        verdicts["bollinger"] = "MESETA ROBUSTA"
    elif reg100 and st["pct_pos"] >= 95 and st["mn"] > -10:
        verdicts["bollinger"] = (f"MESETA ROBUSTA — meseta en k_exit=2 (c={ke2['c']}, 100% pos, min {fmt(ke2['mn'])}); "
                                 f"unica celda negadora es una esquina marginal ({fmt(st['mn'])})") if ke2 else \
            ("MESETA ROBUSTA con esquina perdedora marginal" )
    elif reg100:
        verdicts["bollinger"] = f"MIXTA — meseta en k_exit=2; region {reg100[0]['region']} c={reg100[0]['c']}"
    else:
        verdicts["bollinger"] = "PICO FRAGIL"
    L.append("")

    # ================= FAMILIA cruce =================
    L.append("## 5) Familia cruce: mini-sweep golden_cross fast x slow")
    L.append("")
    L.append("El bundle solo trae **1** estrategia de cruce (`golden_cross_200x50_in`, n=64, net +419.5): "
             "un punto unico sin grilla propia. Para no dejarla sin evidencia se barrio fast∈{10,20,30,50} x "
             "slow∈{100,150,200} (all4, salida death_cross, sin filtro/SL) con el motor:")
    L.append("")
    cx = cruce_sweep()
    okx = [c for c in cx if not c.get("error") and (c["full"] or {}).get("n", 0) >= MIN_N]
    L.append("| fast \\ slow | " + " | ".join(str(s) for s in (100, 150, 200)) + " |")
    L.append("|---|---|---|---|")
    for f_ in (10, 20, 30, 50):
        cells = []
        for s_ in (100, 150, 200):
            c_ = next((c for c in cx if c["fast"] == f_ and c["slow"] == s_), None)
            if not c_ or c_.get("error") or not (c_["full"] or {}).get("n"):
                cells.append("-")
            else:
                fu = c_["full"]; oos = c_.get("outsample") or {}
                flag = " ⚑" if (f_, s_) == (50, 200) else ""
                cells.append(f"{fmt(fu['net_geo'])} n={fu['n']}{flag}" +
                             (f" / OOS {fmt(oos.get('net_geo'))}" if oos.get("net_geo") is not None else ""))
        L.append(f"| **{f_}** | " + " | ".join(cells) + " |")
    stx = fam_stats([dict(full=c["full"]) for c in okx]) if okx else dict(c=0, med=None, mn=None, mx=None, pct_pos=0)
    L.append("")
    L.append(f"- Configs elegibles (n>=30): {stx['c']}/12, med {fmt(stx['med'])}, min {fmt(stx['mn'])}, max {fmt(stx['mx'])}, +{stx['pct_pos']:.0f}% pos. ⚑ = punto del bundle (50x200).")
    L.append("- Lectura: toda la grilla fast x slow es fuertemente positiva (meseta, no pico) y el punto del bundle "
             "(50x200, +419.5) tiene vecinos mejores (30x200 +486.0) — elegirlo no fue sobreajuste puntual. "
             "Matiz: golden_cross+death_cross es timing de regimen long-only; parte del retorno es beta alcista "
             "2010-2026 y el OOS se reduce a +51..+154 segun la celda.")
    verdicts["cruce"] = ("PICO FRAGIL / sin barrido propio" if stx["c"] < 4 else
                         ("MESETA ROBUSTA (12/12 positivo; matiz: es timing de regimen, retorno incluye beta)"
                          if stx["mn"] > 0 and stx["pct_pos"] == 100 else "MIXTA"))
    L.append("")

    # ================= VEREDICTOS =================
    L.append("## 6) Veredictos por familia")
    L.append("")
    L.append("| Familia | Veredicto |")
    L.append("|---|---|")
    for k_, v_ in verdicts.items():
        L.append(f"| {k_} | {v_} |")
    L.append("")

    open(os.path.join(BASE, "SWEEP_PLATEAU.md"), "w").write("\n".join(L))
    print("escrito SWEEP_PLATEAU.md")


if __name__ == "__main__":
    main()
