#!/usr/bin/env python3
"""Validacion walk-forward rodante (Agente E) — reemplaza el split unico 2016.

Protocolo (ventanas expansivas, test de 5 anos):
  W1: train 2000-2010 -> test 2011-2015
  W2: train 2000-2015 -> test 2016-2020
  W3: train 2000-2020 -> test 2021-2026

Dos modos por estrategia finalista:
  1) PARAMS FIJOS: la misma config se corre en cada ventana de test.
  2) SELECCION WALK-FORWARD (familias parametricas): dentro de cada train window
     se elige la config con mejor net_geo IS sujeto a n>=50, y SOLO esa config se
     aplica a la siguiente ventana de test. Simula honestamente a un analista que
     solo ve datos pasados.

Referencia: B&H geo (col adjclose) en las mismas ventanas de test.

Solo escribe cache/walkforward_results.json y WALKFORWARD_E.md. No toca nada mas.
"""
import json, os, sys, itertools

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe  # noqa: E402
from bb_extra import bb_reversion  # noqa: E402
from bb_extra2 import make_fns as make_fns_bb2, run_bb_kind  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_JSON = os.path.join(BASE, "cache", "walkforward_results.json")
OUT_MD = os.path.join(BASE, "WALKFORWARD_E.md")
ALL4 = ["SPY", "QQQ", "DIA", "IWM"]

WINDOWS = [  # (nombre, train_hasta_year_exclusivo, test_desde, test_hasta_inclusivo)
    ("W1 2011-2015", 2011, 2011, 2015),
    ("W2 2016-2020", 2016, 2016, 2020),
    ("W3 2021-2026", 2021, 2021, 2026),
]

MIN_N_IS = 50


# ---------------------------------------------------------------- helpers ----
def slice_by_year(rows, y0, y1):
    return [r for r in rows if y0 <= int(r["date"][:4]) <= y1]


def window_data(data, y0, y1):
    return {s: slice_by_year(v, y0, y1) for s, v in data.items()}


def agg(per_sym):
    """Convencion del leaderboard (igual que run_all.summarize / sweep_a.agg)."""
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


def run_engine(spec, data):
    from engine import run_strategy
    return run_strategy(spec, data)


def run_bb1(rows_map, **kw):
    """Motor bb_extra.py (comision propia 0.001)."""
    out = {}
    for sym in ("SPY", "QQQ", "DIA", "IWM"):
        if sym not in rows_map:
            continue
        b = bb_reversion(rows_map[sym], **kw)
        out[sym] = dict(n=b["n"], wr=b["wr"], ret_net=b["net"], dd=b["dd"])
    return out


def run_bb2(rows_map, spec):
    """Motor bb_extra2.py (IBS/Williams/CMO)."""
    out = {}
    build = make_fns_bb2(spec)
    for sym in ("SPY", "QQQ", "DIA", "IWM"):
        if sym not in rows_map:
            continue
        buy, ex = build(rows_map[sym])
        b = run_bb_kind(rows_map[sym], buy, ex)
        out[sym] = dict(n=b["n"], wr=b["wr"], ret_net=b["net"], dd=b["dd"])
    return out


def bh_geo(data, y0, y1):
    """B&H geo (adjclose) sobre la ventana de test, mismo universo 4 ETFs."""
    vals = []
    for sym in ALL4:
        rows = data.get(sym)
        if not rows:
            continue
        w = slice_by_year(rows, y0, y1)
        if len(w) < 2:
            continue
        vals.append((w[-1]["c"] / w[0]["c"] - 1) * 100)
    prod = 1.0
    for v in vals:
        prod *= (1 + v / 100)
    return round((prod ** (1.0 / len(vals)) - 1) * 100, 1)


def run_spec(spec, data):
    """Dispatch segun el tipo de motor del spec."""
    if "kind_bb" in spec:
        return run_bb1(data, **spec["kind_bb"])
    if "kind_bb2" in spec:
        return run_bb2(data, spec["kind_bb2"])
    return run_engine(spec, data)


# ------------------------------------------------------------- finalists ----
def finalist_specs():
    """(nombre, spec) — specs reconstruidos de catalog.py / queue.json."""
    return [
        ("dip_3down_nofilter", dict(
            universe=["SPY"], filter=None, setup={"kind": "lower_closes", "k": 3},
            entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None, leverage=1)),
        ("rsi2_all4_sl3_tp6", dict(
            universe=ALL4, filter={"kind": "sma", "n": 200},
            setup={"kind": "rsi_dip", "n": 2, "level": 15}, entry="next_open",
            exit={"kind": "tp_sl", "tp_pct": 6.0}, sl={"mode": "pct", "v": 3.0}, leverage=1)),
        ("rsi2_below_10_x2", dict(
            universe=["SPY"], filter={"kind": "sma", "n": 200},
            setup={"kind": "rsi_dip", "n": 2, "level": 10}, entry="next_open",
            exit={"kind": "above_sma", "n": 5}, sl=None, leverage=2)),
        ("WilliamsR5-QQQ (web)", dict(
            universe=["QQQ"], filter=None, setup={"kind": "lowest_close", "n": 5},
            entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None)),
        ("Cutler RSI3-10 QQQ (web)", dict(
            universe=["QQQ"], filter=None, setup={"kind": "rsi_dip", "n": 3, "level": 10},
            entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None)),
        ("bb20_k15_trend", dict(kind_bb=dict(n=20, k=1.5, trend=True))),
        ("ibs_buy02_exit08_notrend", dict(
            kind_bb2=dict(bb_kind="ibs", buy_below=0.2, exit_above=0.8, trend=False))),
        ("dip_3down_tp4_sl2", dict(
            universe=["SPY"], filter={"kind": "sma", "n": 200},
            setup={"kind": "lower_closes", "k": 3}, entry="next_open",
            exit={"kind": "tp_sl", "tp_pct": 4.0}, sl={"mode": "pct", "v": 2.0}, leverage=1)),
    ]


# ------------------------------------------------- parameter families -------
def family_dip_grid():
    """Subset ~12 configs: k x exit_sma en SPY sin filtro ni SL (meseta hallada por Agente A)."""
    cfgs = []
    for k in (2, 3, 4):
        for xn in (3, 5, 10, 20):
            spec = dict(universe=["SPY"], filter=None, setup={"kind": "lower_closes", "k": k},
                        entry="next_open", exit={"kind": "above_sma", "n": xn},
                        sl=None, leverage=1)
            cfgs.append((dict(k=k, exit=f"sma{xn}"), spec))
    return cfgs


def family_rsi2_grid():
    """~8 configs: level x TP/SL en los 4 ETFs con filtro SMA200 (paquete redes)."""
    cfgs = []
    for lvl in (10, 15):
        for tp in (4.0, 6.0):
            for slv in (2.0, 3.0):
                spec = dict(universe=ALL4, filter={"kind": "sma", "n": 200},
                            setup={"kind": "rsi_dip", "n": 2, "level": lvl}, entry="next_open",
                            exit={"kind": "tp_sl", "tp_pct": tp},
                            sl={"mode": "pct", "v": slv}, leverage=1)
                cfgs.append((dict(level=lvl, tp=f"{tp:g}", sl=f"{slv:g}"), spec))
    return cfgs


def walkforward_select(family_name, grid, data):
    """Para cada ventana: elegir por IS(train), aplicar al test siguiente."""
    out = []
    for wname, train_end, t0, t1 in WINDOWS:
        train = window_data(data, 2000, train_end - 1)
        test = window_data(data, t0, t1)
        scored = []
        for params, spec in grid:
            a_is = agg(run_spec(spec, train))
            if a_is["n"] >= MIN_N_IS and a_is["net_geo"] is not None:
                scored.append((a_is["net_geo"], params, spec, a_is))
        pool_n = len(scored)
        if not scored:  # fallback relajado si nada pasa n>=50
            for params, spec in grid:
                a_is = agg(run_spec(spec, train))
                if a_is["n"] and a_is["net_geo"] is not None:
                    scored.append((a_is["net_geo"], params, spec, a_is))
        scored.sort(key=lambda x: -x[0])
        best_geo, best_params, best_spec, best_is = scored[0]
        a_test = agg(run_spec(best_spec, test))
        # rendimiento del peor/mediano para contexto de estabilidad de eleccion
        med_geo = round(scored[len(scored) // 2][0], 1) if len(scored) >= 3 else None
        out.append(dict(window=wname, pool=pool_n,
                        chosen=best_params, is_net_geo=round(best_geo, 1),
                        is_n=best_is["n"], test=a_test))
    return out


# ------------------------------------------------------------------ main ----
def main():
    data = load_universe()
    results = {"protocol": [dict(w=w, train=f"2000-{te-1}", test=f"{t0}-{t1}")
                            for w, te, t0, t1 in WINDOWS],
               "bh_geo": {w: bh_geo(data, t0, t1) for w, _, t0, t1 in WINDOWS},
               "fixed": {}, "wf_selection": {}}

    print("B&H geo por ventana:", results["bh_geo"])

    # 1) finalists con params fijos
    for name, spec in finalist_specs():
        rows = {}
        for wname, _, t0, t1 in WINDOWS:
            a = agg(run_spec(spec, window_data(data, t0, t1)))
            rows[wname] = a
            print(f"FIXED {name:28s} {wname}: n={a['n']:4d} wr={a['wr']} net_geo={a['net_geo']} dd={a['dd']}")
        results["fixed"][name] = rows

    # 2) seleccion walk-forward de familias
    for fam, grid in (("dip_3down_grid", family_dip_grid()), ("rsi2_tp_sl_grid", family_rsi2_grid())):
        seq = walkforward_select(fam, grid, data)
        results["wf_selection"][fam] = seq
        for s in seq:
            t = s["test"]
            print(f"WFSEL {fam:14s} {s['window']}: chosen={s['chosen']} IS={s['is_net_geo']} "
                  f"| test n={t['n']} wr={t['wr']} net_geo={t['net_geo']} dd={t['dd']}")

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump(results, open(OUT_JSON + ".tmp", "w"), indent=1)
    os.replace(OUT_JSON + ".tmp", OUT_JSON)
    write_md(results)
    print(f"\nescrito {OUT_JSON} y {OUT_MD}")


def fmt_cell(a):
    if not a or a["n"] == 0:
        return "—"
    wr = f"{a['wr']:.1f}" if a["wr"] is not None else "—"
    ng = f"{a['net_geo']:+.1f}" if a["net_geo"] is not None else "—"
    return f"{a['n']} | {wr} | {ng} | {a['dd']:.1f}"


def write_md(res):
    ws = [w for w, _, _, _ in [(x["w"], 0, 0, 0) for x in res["protocol"]]]
    L = []
    L.append("# Walk-forward rodante — Agente E\n")
    L.append("Protocolo: ventanas expansivas de train, test de 5 años (2011-2015 / 2016-2020 / "
             "2021-2026). Reemplaza el split único 2016. Convención del leaderboard: `net_geo` = "
             "media geométrica entre símbolos de ret_net (comisión 5 bps/lado en engine, 10 bps en "
             "motores bb), DD máximo por símbolo, n agregado.\n")
    L.append("| ventana train→test | B&H geo (4 ETFs) |")
    L.append("|---|---:|")
    for p in res["protocol"]:
        L.append(f"| {p['w']} (train {p['train']}) | **{res['bh_geo'][p['w']]:+.1f}%** |")
    L.append("")

    # --- tabla finalists fijos ---
    L.append("## 1. Finalistas con parámetros fijos en las 3 ventanas de test\n")
    L.append("Por celda: `n | win% | net_geo% | dd máx%`.\n")
    L.append("| estrategia | " + " || ".join(ws) + " |")
    L.append("|---|" + "---|" * len(ws))
    for name, rows in res["fixed"].items():
        cells = " | ".join(fmt_cell(rows[w]) if rows[w]["n"] else "—" for w in ws)
        L.append(f"| {name} | {cells} ||")
    L.append("")

    # --- tabla wf selection ---
    L.append("## 2. Selección walk-forward (qué params se habrían elegido solo con datos pasados)\n")
    L.append("Criterio de selección: mejor `net_geo` IS dentro del train, exigencia n_IS ≥ 50.\n")
    for fam, seq in res["wf_selection"].items():
        L.append(f"### Familia {fam}\n")
        L.append("| ventana | params elegidos (IS net_geo / n) | test: n | wr% | **net_geo%** | dd% | B&H geo% |")
        L.append("|---|---|---:|---:|---:|---:|---:|")
        for s in seq:
            t = s["test"]
            ptxt = ", ".join(f"{k}={v}" for k, v in s["chosen"].items())
            L.append(f"| {s['window']} (IS eligió) | {ptxt} ({s['is_net_geo']:+.1f}% / n{s['is_n']}) "
                     f"| {t['n']} | {t['wr']} | **{t['net_geo']:+.1f}** | {t['dd']} | {res['bh_geo'][s['window']]:+.1f} |")
        L.append("")

    # --- veredictos + conclusiones de regimen ---
    L.append("## 3. Veredicto de consistencia por finalista\n")
    ws2 = [p["w"] for p in res["protocol"]]
    L.append("| estrategia | W1 | W2 | W3 | ¿positivo en las 3? | tendencia intertemporal |")
    L.append("|---|:-:|:-:|:-:|:-:|---|")

    def sign(v):
        return "✅" if v is not None and v > 0 else ("❌" if v is not None else "—")

    verdict_notes = {
        "dip_3down_nofilter": "positivo siempre pero muy irregular (+22.6 / +8.5 / **+69.4**): no decae, se *acelera* en 2021-2026; el pico W3 con dd 6% sugiere que la reversión sin filtro funciona justo en el régimen inflación/2022-bear",
        "rsi2_all4_sl3_tp6": "positivo siempre (+22.3 / +42.8 / +21.0): borde de meseta, estable pero modesto; W2 (crash 2020) es su mejor ventana",
        "rsi2_below_10_x2": "positivo siempre pero n pequeño por ventana (32-47 trades) y el x2 amplifica ruido: +57.8 → +7.0 → +18.5, muy inestable; la consistencia real está en la versión x1",
        "WilliamsR5-QQQ (web)": "**la más consistente**: +64.7 / +58.4 / **+90.8**, dd ≤ 15.4% siempre y mejorando en el régimen reciente; n alto en las 3 ventanas",
        "Cutler RSI3-10 QQQ (web)": "positivo siempre pero n bajísimo por ventana (17-30 trades): +6.2 en W2 es ruido; señal válida, muestra insuficiente para confiar",
        "bb20_k15_trend": "casi muere en W2 (+0.1 con dd 34.5% — el filtro SMA200 la dejó expuesta en el crash de marzo-2020); se recupera en W3 pero es frágil entre ventanas",
        "ibs_buy02_exit08_notrend": "extraordinariamente consistente (+18.5 / +21.6 / +17.2, n≈500-600/ventana) pero siempre un tercio del B&H: edge plano y pequeño, no decae",
        "dip_3down_tp4_sl2": "positivo siempre (+12.7 / +46.9 / +12.7): pico en W2, vuelve al suelo en el régimen reciente; TP/SL fijos no estabilizan la familia",
    }
    for name, rows in res["fixed"].items():
        vs = [rows[w]["net_geo"] for w in ws2]
        allpos = all(v is not None and v > 0 for v in vs)
        L.append(f"| {name} | {sign(vs[0])} | {sign(vs[1])} | {sign(vs[2])} | "
                 f"{'**sí**' if allpos else 'no'} | {verdict_notes.get(name, '')} |")
    L.append("")

    L.append("### Selección walk-forward: ¿qué habría hecho un analista sin ver el futuro?\n")
    dip = res["wf_selection"]["dip_3down_grid"]
    rsi = res["wf_selection"]["rsi2_tp_sl_grid"]
    L.append(f"- **dip_3down grid (12 configs)**: la selección IS cambia cada ventana "
             f"({', '.join(', '.join(f'{k}={v}' for k, v in s['chosen'].items()) for s in dip)}) y el OOS es malo: "
             f"**{dip[0]['test']['net_geo']:+.1f}% / {dip[1]['test']['net_geo']:+.1f}% / {dip[2]['test']['net_geo']:+.1f}%**. "
             "El selector IS persigue picos (sma3 y sma10, las dos salidas que el sweep A ya marcó como trampa) en vez de la meseta k=3/sma5. "
             "**Optimizar params IS dentro de esta familia NO generaliza: es la prueba más clara de overfitting del pipeline.**")
    L.append(f"- **rsi2 tp_sl grid (8 configs)**: elige `level=15, tp=6, sl=3` en las 3 ventanas y entrega "
             f"**{rsi[0]['test']['net_geo']:+.1f}% / {rsi[1]['test']['net_geo']:+.1f}% / {rsi[2]['test']['net_geo']:+.1f}%** — exactamente el finalista fijo. "
             "La familia tiene un edge genuino y la elección IS es *estable* (mismo winner en los 3 trains): selección walk-forward honesta = resultados replicados.")
    L.append("")

    L.append("## 4. ¿Qué edges sobreviven el régimen reciente 2021-2026 (inflación, bear 2022, bull IA)?\n")
    w3 = ws2[2]
    bh3 = res["bh_geo"][w3]
    L.append(f"B&H geo en W3 = **{bh3:+.1f}%**. Sobrevivientes con edge real y creciente:\n")
    L.append(f"- **WilliamsR5-QQQ (lowest_close n=5 → exit sma5, sin filtro)**: {res['fixed']['WilliamsR5-QQQ (web)'][w3]['net_geo']:+.1f}% en W3 "
             "(la mejor ventana de las 3), dd solo 15.4%, wr ~70% estable. El edge buy-weakness-en-momentum es el único que *mejora* en el régimen reciente.")
    d3 = res["fixed"]["dip_3down_nofilter"][w3]
    L.append(f"- **dip_3down sin filtro ni SL**: {d3['net_geo']:+.1f}% con dd {d3['dd']}% en W3 — el 2022 bear y los dips de 2024/2025 le dieron carne; "
             "ojo: su historial interventanas es errático, la supervivencia reciente no garantiza estabilidad futura.")
    ib = res["fixed"]["ibs_buy02_exit08_notrend"]
    L.append(f"- **IBS buy<0.2/exit>0.8**: {ib[w3]['net_geo']:+.1f}% con n={ib[w3]['n']} — edge pequeño pero estadísticamente sólido en las 3 ventanas; "
             "es el único candidato cuyo tamaño de efecto (~+18%/5años geo) es demasiado estable para ser suerte, aunque pierde 4-5x contra B&H.")
    L.append(f"- **rsi2_all4_sl3_tp6**: {res['fixed']['rsi2_all4_sl3_tp6'][w3]['net_geo']:+.1f}% en W3 — sobrevive el nuevo régimen pero sin crecer; "
             "confirmado como la única familia donde la selección paramétrica walk-forward funciona.")
    L.append("\nNo sobreviven / frágiles:\n")
    bb = res["fixed"]["bb20_k15_trend"]
    r2x = res["fixed"]["rsi2_below_10_x2"]
    cu = res["fixed"]["Cutler RSI3-10 QQQ (web)"]
    L.append(f"- **bb20_k15_trend**: +0.1% en W2 con dd {bb['W2 2016-2020']['dd']}% — el filtro SMA200 la mantuvo comprada en el crash de 2020; "
             "la regla viral de reddit no es robusta entre ventanas.")
    L.append(f"- **rsi2_below_10_x2**: {r2x['W2 2016-2020']['net_geo']:+.1f}% en W2 con n=32 — el apalancamiento x2 sobre una señal de baja frecuencia "
             "convierte vacíos de señal en ventanas muertas; no es un edge, es beta con suerte.")
    L.append(f"- **Cutler RSI3-10**: {cu['W2 2016-2020']['net_geo']:+.1f}% (n=17) — imposible distinguir señal de ruido a este n por ventana; "
             "el +448% full-sample del leaderboard está dominado por W3.")
    L.append("\n**Conclusión Agente E**: con el split único 2016 los finalistas parecían uniformemente fuertes; el walk-forward en 3 ventanas revela que solo "
             "**WilliamsR5-QQQ, rsi2 TP6/SL3 y IBS** tienen edges consistentes a través de todos los regímenes — y aun así ninguno supera al B&H geo "
             f"(+{res['bh_geo'][ws2[0]]:.0f}/{res['bh_geo'][ws2[1]]:.0f}/{res['bh_geo'][w3]:.0f}%) en ninguna ventana. La selección paramétrica IS solo es fiable en la familia rsi2; "
             "en dip_3down el selector IS compra las trampas del grid (sma3/sma10) y pierde dinero OOS.")

    with open(OUT_MD, "w") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
