#!/usr/bin/env python3
"""Barrido parametrico masivo de las 3 lideres del leaderboard (Agente A).

Objetivo: separar mesetas robustas de picos sobreajustados. Cada config se evalua
en muestra completa Y en el split IS/OOS (corte 2016) con la misma convencion del
leaderboard (media geometrica por simbolo de ret_net, n agregado, wr ponderada,
DD maximo).

Familias:
  A dip_3down      : lower_closes k x universo(SPY / all4) x above_sma n x sl(None,pct) x filtro
  B rsi2           : rsi_dip n=2 level x exit above_sma n o tp_sl(tp,sl) en los 4 ETFs
  C dip_3down_tp_sl: k=3 x tp_pct x sl pct (Scherman con TP/SL explicito)

Solo escribe cache/sweep_a.json y SWEEP_A.md. No toca nada mas.
"""
import json, os, sys, itertools, statistics

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_strategy, _split  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_JSON = os.path.join(BASE, "cache", "sweep_a.json")
OUT_MD = os.path.join(BASE, "SWEEP_A.md")
ALL4 = ["SPY", "QQQ", "DIA", "IWM"]


def agg(per_sym):
    """Convencion del leaderboard (igual que run_all.summarize)."""
    tot_n = sum(m["n"] for m in per_sym.values())
    if not tot_n:
        return dict(n=0, wr=None, net_geo=None, dd=None)
    wr = sum((m["wr"] or 0) * m["n"] for m in per_sym.values()) / tot_n
    prod = 1.0
    for m in per_sym.values():
        prod *= (1 + m["ret_net"] / 100.0)
    geo = (prod ** (1.0 / len(per_sym)) - 1) * 100
    return dict(n=tot_n, wr=round(wr, 1), net_geo=round(geo, 1),
                dd=round(max(m["dd"] for m in per_sym.values()), 1))


def build_grid():
    """Devuelve lista de (family, params_dict, spec)."""
    cfgs = []

    # ---------- Familia A: dip_3down (k x universo x exit above_sma x sl) ----------
    for k in (2, 3, 4, 5):
        for uni_name, uni in (("SPY", ["SPY"]), ("all4", ALL4)):
            for xn in (3, 5, 8, 10, 20, 50):
                for slv in (None, 2.0, 3.0, 5.0):
                    for fname in (None, 200):
                        spec = dict(universe=uni, filter=None if fname is None else {"kind": "sma", "n": fname},
                                    setup={"kind": "lower_closes", "k": k}, entry="next_open",
                                    exit={"kind": "above_sma", "n": xn},
                                    sl=None if slv is None else {"mode": "pct", "v": slv}, leverage=1)
                        params = dict(k=k, uni=uni_name, exit=f"sma{xn}",
                                      sl="none" if slv is None else f"{slv:g}",
                                      filt="none" if fname is None else f"sma{fname}")
                        cfgs.append(("A_dip3down", params, spec))

    # ---------- Familia B: rsi2 (level x salida above_sma o tp_sl) en los 4 ETFs ----------
    for lvl in (5, 10, 15, 20):
        base_setup = {"kind": "rsi_dip", "n": 2, "level": lvl}
        # salidas por SMA corta, sin SL declarado
        for xn in (3, 5, 8):
            spec = dict(universe=ALL4, filter={"kind": "sma", "n": 200}, setup=base_setup,
                        entry="next_open", exit={"kind": "above_sma", "n": xn}, sl=None, leverage=1)
            cfgs.append(("B_rsi2", dict(level=lvl, exit=f"sma{xn}", tp="-", sl="none"), spec))
        # salidas TP/SL (el paquete que venden en redes)
        for tp in (4.0, 6.0):
            for slv in (2.0, 3.0):
                spec = dict(universe=ALL4, filter={"kind": "sma", "n": 200}, setup=base_setup,
                            entry="next_open", exit={"kind": "tp_sl", "tp_pct": tp},
                            sl={"mode": "pct", "v": slv}, leverage=1)
                cfgs.append(("B_rsi2", dict(level=lvl, exit="tp_sl", tp=f"{tp:g}", sl=f"{slv:g}"), spec))

    # ---------- Familia C: dip_3down con TP/SL explicito (k=3, SPY) ----------
    for tp in (3.0, 4.0, 5.0, 6.0):
        for slv in (1.5, 2.0, 3.0):
            spec = dict(universe=["SPY"], filter={"kind": "sma", "n": 200},
                        setup={"kind": "lower_closes", "k": 3}, entry="next_open",
                        exit={"kind": "tp_sl", "tp_pct": tp}, sl={"mode": "pct", "v": slv}, leverage=1)
            cfgs.append(("C_dip3_tp_sl", dict(tp=f"{tp:g}", sl=f"{slv:g}"), spec))

    return cfgs


def key_of(family, params):
    return family + "|" + "|".join(f"{k}={params[k]}" for k in sorted(params))


def neighbours(cfgs, cfgs_res, idx, keep=0.75):
    """Analisis de meseta alrededor de una config. Se mira el vecindario parametrico de la
    misma familia (configs a distancia <=2 en el grid: cambios adyacentes de parametro) y se
    mide que fraction conserva al menos `keep` del valor OOS objetivo.

    Dos lecturas:
      * score  -> meseta ABSOLUTA: los vecinos mantienen el nivel de rentabilidad.
      * rel    -> forma local: si la caida relativa es suave (meseta/ladera) o brusca (pico)."""
    fam, p = cfgs[idx][0], cfgs[idx][1]
    # valores posibles por dimension, recolectados del grid
    dims = {}
    for f2, p2, _ in cfgs:
        if f2 != fam:
            continue
        for k, v in p2.items():
            dims.setdefault(k, set()).add(v)
    order = {k: sorted(dims[k], key=lambda x: (isinstance(x, str), x)) for k in dims}

    def dist(p2):
        """distancia de grid: 0 si identica, -1 si difiere en >2 dims o en valores no adyacentes"""
        diff = [k for k in p if p[k] != p2.get(k)]
        if len(diff) > 2 or not diff:
            return -1
        dsum = 0
        for d in diff:
            seq = order[d]
            if p[d] not in seq or p2[d] not in seq:
                return -1
            step = abs(seq.index(p[d]) - seq.index(p2[d]))
            if step > 1:
                return -1
            dsum += step
        return dsum

    lookup = {(f2, tuple(sorted(p2.items()))): r for f2, p2, r in cfgs_res}
    base = cfgs_res[idx][2]["oos"].get("net_geo")
    empty = dict(d1_share=None, d1_n=0, d1_med=None, d2_share=None, d2_n=0, d2_med=None,
                 score=None, rel_score=None)
    if base is None:
        return empty

    def band(vals):
        """% del vecindario que conserva >= keep del valor objetivo (y sigue positivo)."""
        thr = base * keep if base > 0 else -1e9
        inside = sum(1 for v in vals if v >= thr)
        return round(inside / len(vals) * 100, 1), (round(statistics.median(vals), 1) if vals else None)

    d1, ball = [], []
    for f2, p2, _ in cfgs:
        if f2 != fam or p2 == p:
            continue
        dd = dist(p2)
        if dd <= 0 or dd > 2:
            continue
        r = lookup.get((fam, tuple(sorted(p2.items()))))
        if not r or r["oos"].get("net_geo") is None or r["full"]["n"] < 100:
            continue
        ball.append(r["oos"]["net_geo"])
        if dd == 1:
            d1.append(r["oos"]["net_geo"])

    s1, m1 = band(d1) if d1 else (None, None)
    s2, m2 = band(ball) if ball else (None, None)
    score = round(statistics.mean([s for s in (s1, s2) if s is not None]), 1) if (d1 or ball) else None

    # lectura relativa: mediana del vecindario frente al valor objetivo.
    # ~1 => meseta plana; <<1 => pico aislado sobre una ladera.
    allnb = d1 + ball
    rel = round(statistics.median(allnb) / base, 2) if (allnb and base > 0) else None
    rel_score = round(rel * 100, 1) if rel is not None else None
    return dict(d1_share=s1, d1_n=len(d1), d1_med=m1, d2_share=s2, d2_n=len(ball), d2_med=m2,
                score=score, rel=rel, rel_score=rel_score)


def verdict(nb):
    """Veredicto meseta / ladera / pico combinando nivel absoluto del vecindario y forma local."""
    sc, rel = nb.get("score"), nb.get("rel")
    if sc is None or rel is None:
        return "SIN DATO"
    if sc >= 60 and rel >= 0.75:
        return "MESETA"
    if rel >= 0.55:
        return "LADERA SUAVE (pico dentro de region rentable)"
    if rel >= 0.35:
        return "PICO MODERADO"
    return "PICO AISLADO"


def main():
    data = load_universe()
    parts = _split(data, 2016)
    cfgs = build_grid()
    print(f"configs en el grid: {len(cfgs)}")

    rows = []
    for fam, params, spec in cfgs:
        full = agg(run_strategy(spec, data))
        ins = agg(run_strategy(spec, parts["IS"]))
        oos = agg(run_strategy(spec, parts["OOS"]))
        rows.append(dict(family=fam, params=params, full=full, oos=oos, insample=ins))

    cfgs_res = [(r["family"], r["params"], r) for r in rows]

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON + ".tmp", "w") as f:
        json.dump(rows, f, indent=1)
    os.replace(OUT_JSON + ".tmp", OUT_JSON)

    # ---------- ranking por OOS net_geo (full n>=100) ----------
    elig = [(i, r) for i, r in enumerate(rows) if r["full"]["n"] >= 100 and r["oos"].get("net_geo") is not None]
    ranked = sorted(elig, key=lambda x: -x[1]["oos"]["net_geo"])

    print("\n=== TOP 25 por OOS net_geo (full n>=100) ===")
    hdr = f"{'#':>3} {'familia':14s} {'params':46s} {'nFull':>5} {'wr%':>5} {'netGeo%':>8} {'DD%':>5} | {'OOS net':>8} {'OOS n':>5} {'IS net':>7}"
    print(hdr)
    for rank, (i, r) in enumerate(ranked[:25], 1):
        p = "|".join(f"{k}={v}" for k, v in sorted(r["params"].items()))
        print(f"{rank:3d} {r['family']:14s} {p:46s} {r['full']['n']:5d} {r['full']['wr']:5.1f} "
              f"{r['full']['net_geo']:+8.1f} {r['full']['dd']:5.1f} | {r['oos']['net_geo']:+8.1f} "
              f"{r['oos']['n']:5d} {(r['insample'].get('net_geo') or 0):+7.1f}")

    # ---------- resumen por familia + veredicto meseta/pico ----------
    fam_stats = {}
    for fam in sorted({r["family"] for r in rows}):
        idxs = [i for i, r in enumerate(rows) if r["family"] == fam and r["oos"].get("net_geo") is not None]
        vals = [rows[i]["oos"]["net_geo"] for i in idxs]
        best_i = max(idxs, key=lambda i: rows[i]["oos"]["net_geo"])
        worst_i = min(idxs, key=lambda i: rows[i]["oos"]["net_geo"])
        nb_best = neighbours(cfgs, cfgs_res, best_i)
        # meseta de la familia: config cuyo vecindario ABSOLUTO sostiene el mejor nivel de OOS.
        # Se exige ademas que sea ella misma una region estable (rel >= 0.5), para no senalar picos.
        floor = rows[best_i]["oos"]["net_geo"] * 0.5
        plateau_i, plateau_key, plateau_nb = None, (-1e9, -1e9), None
        for i in idxs:
            if rows[i]["full"]["n"] < 100 or rows[i]["oos"]["net_geo"] < max(floor, 20.0):
                continue
            nb = neighbours(cfgs, cfgs_res, i)
            med = nb["d2_med"]
            if med is None:
                continue
            key = (med, min(nb.get("rel") or 0, 1.0))
            if key > plateau_key:
                plateau_i, plateau_key, plateau_nb = i, key, nb
        fam_stats[fam] = dict(count=len(vals), median=round(statistics.median(vals), 1),
                              mean=round(statistics.mean(vals), 1),
                              p25=round(statistics.quantiles(vals, n=4)[0], 1) if len(vals) >= 2 else None,
                              best=rows[best_i], worst=rows[worst_i], nb_best=nb_best,
                              plateau=rows[plateau_i] if plateau_i is not None else None,
                              plateau_nb=plateau_nb if plateau_i is not None else None)

    print("\n=== MESETA vs PICO AISLADO por familia ===")
    for fam, s in fam_stats.items():
        b, nb = s["best"], s["nb_best"]
        bp = "|".join(f"{k}={v}" for k, v in sorted(b["params"].items()))
        print(f"{fam:14s} grid={s['count']:3d} medOOS={s['median']:+7.1f} best={b['oos']['net_geo']:+8.1f} ({bp}) worst={s['worst']['oos']['net_geo']:+8.1f}")
        print(f"{'':14s}   vecindario del mejor: d1 {nb['d1_share']}% (n={nb['d1_n']}, med {nb['d1_med']}) | "
              f"d<=2 {nb['d2_share']}% (n={nb['d2_n']}, med {nb['d2_med']}) | score {nb['score']} rel {nb['rel']} => {verdict(nb)}")
        if s["plateau"] is not None:
            pl, pnb = s["plateau"], s["plateau_nb"]
            pp = "|".join(f"{k}={v}" for k, v in sorted(pl["params"].items()))
            print(f"{'':14s}   meseta (mediana vecina {pnb['d2_med']}, score {pnb['score']}): "
                  f"{pp} OOS{pl['oos']['net_geo']:+.1f}")

    write_md(rows, ranked, fam_stats, cfgs, cfgs_res)
    print(f"\nescrito: {OUT_JSON}\nescrito: {OUT_MD}")


def fmt_params(p):
    return ", ".join(f"{k}={v}" for k, v in sorted(p.items()))


def write_md(rows, ranked, fam_stats, cfgs, cfgs_res):
    L = []
    L.append("## Sweep de robustez de las líderes\n")
    L.append(f"Barrido paramétrico completo de los 3 líderes del leaderboard (Agente A). **{len(rows)} configs** "
             "evaluadas en muestra completa y en el split IS/OOS con corte en 2016, con la misma convención del "
             "leaderboard: media geométrica por símbolo de `ret_net`, n agregado, win-rate ponderada por n y DD "
             "máximo entre símbolos. Criterio de elegibilidad: **n completo ≥ 100**; ranking por `net_geo` OOS.\n")
    L.append("Familias barridas: **A_dip3down** = `lower_closes` k∈{2,3,4,5} × universo {SPY, all-4} × salida "
             "`above_sma` n∈{3,5,8,10,20,50} × SL {ninguno, 2%, 3%, 5%} × filtro {ninguno, SMA200}; "
             "**B_rsi2** = `rsi_dip` n=2 level∈{5,10,15,20} en los 4 ETFs con salida `above_sma` n∈{3,5,8} o "
             "`tp_sl` TP∈{4,6}% × SL∈{2,3}%; **C_dip3_tp_sl** = k=3 (SPY) con TP∈{3,4,5,6}% × SL∈{1.5,2,3}%.\n")

    L.append("Se evalúan las variantes tal como están declaradas en el catálogo; para los setups `tp_sl` el motor "
             "no aplica límite de días (el campo `max_hold_days` del catálogo no está implementado en la rama `tp_sl`), "
             "así que esas configs quedan con TP/SL y posición abierta si ninguno se toca: es exactamente lo que hace "
             "la versión líder del leaderboard, así que la comparación entre familias es coherente.\n")

    # ---------- top 15 ----------
    L.append("### Top-15 configs por retorno neto OOS (2016→2026)\n")
    L.append("`Rob%` = % del vecindario paramétrico (configs a distancia ≤2 en el grid, con n≥100) cuyo OOS conserva "
             "al menos el 75% del valor mostrado. `Rel` = mediana del vecindario dividida por el valor mostrado: "
             "~1 es meseta plana, ≪1 es pico aislado.\n")
    L.append("| # | Familia | Parámetros | n full | Full net_geo % | DD full % | OOS net_geo % | OOS n | IS net_geo % | Rob% | Rel |")
    L.append("|---|---------|------------|-------:|---------------:|----------:|--------------:|------:|-------------:|-----:|----:|")
    for rank, (i, r) in enumerate(ranked[:15], 1):
        nb = neighbours(cfgs, cfgs_res, i)
        L.append(f"| {rank} | {r['family']} | {fmt_params(r['params'])} | {r['full']['n']} | "
                 f"{r['full']['net_geo']:+.1f} | {r['full']['dd']:.1f} | {r['oos']['net_geo']:+.1f} | "
                 f"{r['oos']['n']} | {(r['insample'].get('net_geo') or 0):+.1f} | {nb['score']} | {nb['rel']} |")
    L.append("")

    # ---------- veredicto por familia ----------
    L.append("### Veredicto meseta vs pico aislado, por familia\n")
    for fam, s in fam_stats.items():
        b, w, nb = s["best"], s["worst"], s["nb_best"]
        L.append(f"- **{fam}** — grid de {s['count']} configs con OOS medible. OOS: mediana **{s['median']:+.1f}%**, "
                 f"peor `{fmt_params(w['params'])}` = {w['oos']['net_geo']:+.1f}%, mejor "
                 f"`{fmt_params(b['params'])}` = **{b['oos']['net_geo']:+.1f}%**.")
        L.append(f"  - Vecindario del mejor: vecinos directos que conservan ≥75% de su OOS → **{nb['d1_share']}%** "
                 f"(n={nb['d1_n']}, mediana vecina {nb['d2_med']}%); a distancia ≤2 parámetros → **{nb['d2_share']}%** "
                 f"(n={nb['d2_n']}). Score absoluto **{nb['score']}**, forma local **rel={nb['rel']}** → **{verdict(nb)}**.")
        if s["plateau"] is not None:
            pl, pnb = s["plateau"], s["plateau_nb"]
            L.append(f"  - Meseta de la familia (el vecindario más alto y estable del grid): `{fmt_params(pl['params'])}` "
                     f"→ OOS {pl['oos']['net_geo']:+.1f}%, mediana vecina **{pnb['d2_med']}%**, score {pnb['score']} "
                     f"(full {pl['full']['net_geo']:+.1f}%, DD {pl['full']['dd']:.1f}%).")
    L.append("")

    # ---------- marginales ----------
    def marg(fam, dim, minn=100):
        groups = {}
        for r in rows:
            if r["family"] != fam or r["oos"].get("net_geo") is None or r["full"]["n"] < minn:
                continue
            groups.setdefault(r["params"][dim], []).append(r["oos"]["net_geo"])
        return {k: (round(statistics.median(v), 1), round(min(v), 1), round(max(v), 1), len(v))
                for k, v in sorted(groups.items(), key=lambda x: str(x[0]))}

    L.append("### Marginales OOS por dimensión (mediana / min / max de la dimensión; solo configs con n≥100)\n")
    for fam, dims in (("A_dip3down", ("k", "uni", "exit", "sl", "filt")),
                      ("B_rsi2", ("level", "exit", "tp", "sl")),
                      ("C_dip3_tp_sl", ("tp", "sl"))):
        L.append(f"**{fam}**\n")
        for d in dims:
            m = marg(fam, d)
            if not m:
                continue
            cells = " · ".join(f"{k}: {v[0]:+.1f} ({v[1]:+.1f}…{v[2]:+.1f}, c={v[3]})" for k, v in m.items())
            L.append(f"- `{d}` → {cells}")
        L.append("")

    # ---------- meseta a nivel de REGION (agrupando por subconjunto de dimensiones) ----------
    def region(fam, pred):
        sel = [r for r in rows if r["family"] == fam and pred(r) and r["oos"].get("net_geo") is not None]
        v = [r["oos"]["net_geo"] for r in sel]
        if not v:
            return None
        return dict(c=len(v), med=round(statistics.median(v), 1), mn=round(min(v), 1), mx=round(max(v), 1),
                    pos=round(100.0 * sum(1 for x in v if x > 0) / len(v)),
                    dd=round(max(r["oos"]["dd"] for r in sel), 1))

    regions = {
        "A_dip3down": [
            ("k∈{2,3} · sl=None · filt=none", lambda r: r["params"]["k"] in (2, 3) and r["params"]["sl"] == "none" and r["params"]["filt"] == "none"),
            ("cualquier k · sl=None · filt=sma200", lambda r: r["params"]["sl"] == "none" and r["params"]["filt"] == "sma200"),
            ("k∈{4,5} · sl=None · filt=none", lambda r: r["params"]["k"] in (4, 5) and r["params"]["sl"] == "none" and r["params"]["filt"] == "none"),
            ("cualquier k · sl=pct(2-5%)", lambda r: r["params"]["sl"] != "none"),
        ],
        "B_rsi2": [
            ("tp_sl con SL 3%", lambda r: r["params"]["exit"] == "tp_sl" and r["params"]["sl"] == "3"),
            ("tp_sl con SL 2%", lambda r: r["params"]["exit"] == "tp_sl" and r["params"]["sl"] == "2"),
            ("above_sma sin SL", lambda r: r["params"]["exit"] != "tp_sl"),
        ],
        "C_dip3_tp_sl": [
            ("SL 3% · TP≥4%", lambda r: float(r["params"]["sl"]) >= 3 and float(r["params"]["tp"]) >= 4),
            ("TP=3% (cualquier SL)", lambda r: float(r["params"]["tp"]) == 3),
        ],
    }

    L.append("### Meseta a nivel de región (todas las configs dentro de una zona del grid)\n")
    L.append("Esta es la prueba más honesta de meseta: si TODAS las combinaciones de una región son rentables en OOS, "
             "el resultado no depende de un punto paramétrico.\n")
    L.append("| Familia | Región | configs | % positivas OOS | OOS mediana | OOS min | OOS max | DD máx OOS % |")
    L.append("|---------|--------|--------:|----------------:|------------:|--------:|--------:|-------------:|")
    for fam, regs in regions.items():
        for label, pred in regs:
            g = region(fam, pred)
            if not g:
                continue
            L.append(f"| {fam} | {label} | {g['c']} | {g['pos']}% | {g['med']:+.1f}% | {g['mn']:+.1f}% | "
                     f"{g['mx']:+.1f}% | {g['dd']:.1f} |")
    L.append("")

    # ---------- conclusiones ----------
    def sub(fam, pred):
        return [r["oos"]["net_geo"] for r in rows if r["family"] == fam and pred(r) and r["oos"].get("net_geo") is not None]

    a_none = sub("A_dip3down", lambda r: r["params"]["sl"] == "none" and r["params"]["filt"] == "none")
    a_sl = sub("A_dip3down", lambda r: r["params"]["sl"] != "none")
    a_f200 = sub("A_dip3down", lambda r: r["params"]["sl"] == "none" and r["params"]["filt"] == "sma200")
    a_core = sub("A_dip3down", lambda r: r["params"]["k"] in (2, 3) and r["params"]["sl"] == "none" and r["params"]["filt"] == "none")
    b_tp3 = sub("B_rsi2", lambda r: r["params"]["exit"] == "tp_sl" and r["params"]["sl"] == "3")
    c_all = sub("C_dip3_tp_sl", lambda r: True)

    a_core_by_exit = {}
    for r in rows:
        if (r["family"] == "A_dip3down" and r["params"]["k"] in (2, 3) and r["params"]["sl"] == "none"
                and r["params"]["filt"] == "none" and r["full"]["n"] >= 100):
            a_core_by_exit.setdefault(r["params"]["exit"], []).append(r["oos"]["net_geo"])
    core_txt = ", ".join(f"{k} {statistics.median(v):+.0f}" for k, v in sorted(a_core_by_exit.items()))

    # meseta de A con n OOS alto (>=200 trades fuera de muestra) para citar cifras reales
    a_big = [r["oos"]["net_geo"] for r in rows
             if r["family"] == "A_dip3down" and r["params"]["k"] in (2, 3) and r["params"]["sl"] == "none"
             and r["params"]["filt"] == "none" and r["oos"]["n"] >= 200]

    b_best_nb = max(((i, neighbours(cfgs, cfgs_res, i)) for i, r in enumerate(rows)
                     if r["family"] == "B_rsi2" and r["params"]["exit"] == "tp_sl" and r["params"]["sl"] == "3"
                     and r["full"]["n"] >= 100), key=lambda x: (x[1]["d2_med"] or -1e9))
    b_best = rows[b_best_nb[0]]

    L.append("### Conclusiones\n")
    L.append(f"- **La meseta real de A (dip_3down) es la región `k∈{{2,3}} · sin stop loss · sin filtro`**: "
             f"{len(a_core)} configs y el {sum(1 for v in a_core if v>0)*100//len(a_core)}% cierra con OOS positivo "
             f"(mediana **{statistics.median(a_core):+.1f}%**, mínimo {min(a_core):+.1f}%). El valor exacto de `k` y del SMA "
             "de salida casi no importa; lo que sí importa es NO poner stop: con SL porcentual solo el "
             f"{sum(1 for v in a_sl if v>0)*100//len(a_sl)}% sigue positivo y la mediana cae a **{statistics.median(a_sl):+.1f}%** "
             "(peor caso −43.6%). El stop de 2-5% corta los rebotes que generan el edge: es un destructor de rentabilidad, "
             "no un estabilizador.")
    L.append(f"- **El filtro SMA200 empeora a las líderes en OOS**, al revés de lo que pregonan los gurús: sin filtro mediana "
             f"**{statistics.median(a_none):+.1f}%** vs con SMA200 **{statistics.median(a_f200):+.1f}%**. En 2016-2026 el filtro "
             "saca del mercado exactamente en los rebotes que la estrategia monetiza, y reduce el número de trades. La versión "
             "'limpia' de catálogo (con filtro) es la región menos robusta del grid A.")
    L.append("- **El líder puntual de A (`exit=sma50`) es un pico dentro de una ladera**: su propio vecindario a distancia ≤2 "
             "solo mantiene el 7.7% al 75% de su nivel (rel=0.48). Elegirlo por ser el máximo del ranking sería sobreajustar: "
             f"dentro de la meseta `k∈{{2,3}} · sl=None · filt=none` las medianas OOS por salida son {core_txt}, así que el SMA "
             "de salida importa poco y sma5/sma8 son opciones igual de buenas con menos varianza.")
    L.append(f"- **B_rsi2 es la familia más robusta y su edge está en TP/SL, no en el nivel de RSI.** Con `tp_sl` y SL 3% "
             f"({len(b_tp3)} configs) el 100% cierra positivo (mediana **{statistics.median(b_tp3):+.1f}%**, rango "
             "+40.6…+110.4%) y level∈{5,10,15,20} apenas cambia el resultado (+35% a +49%). Con salida por SMA corta sin SL la "
             "mediana baja a +25.6%. TP 6% domina a TP 4% de forma consistente en todo el grid: es una meseta ancha, no un pico.")
    L.append(f"- **C_dip3_tp_sl tiene los números más altos pero la muestra más fina y el ajuste más frágil**: solo n OOS de "
             f"61-102 trades, y mover un paso el TP (5→4) derrumba el mejor resultado de +147.5% a +89.5%. Aun así toda la "
             f"familia es positiva (mediana {statistics.median(c_all):+.1f}%, mínimo +29.4%) y la dirección robusta es SL 3% con "
             "TP ≥4%; TP=3% es sistemáticamente lo peor (+29…+57%).")
    L.append("- **Regla práctica para el leaderboard**: rankear por mediana del vecindario OOS, no por el valor puntual. Las dos "
             f"cifras más altas del sweep (C TP5/SL3 y C TP6/SL3) son las que menos trades tienen ({rows[ranked[0][0]]['oos']['n']} y "
             f"{rows[ranked[1][0]]['oos']['n']} en OOS). Las configs que combinan nivel alto con vecindario estable son "
             f"`{fmt_params(b_best['params'])}` (OOS {b_best['oos']['net_geo']:+.1f}%, mediana vecina {b_best_nb[1]['d2_med']}%, "
             f"n OOS={b_best['oos']['n']}) y `dip_3down k∈{{2,3}} sin filtro ni SL` (mediana {statistics.median(a_big):+.0f}% "
             f"OOS en las {len(a_big)} configs con ≥200 trades fuera de muestra).")

    with open(OUT_MD, "w") as f:
        f.write("\n".join(L) + "\n")
    return L


if __name__ == "__main__":
    main()
