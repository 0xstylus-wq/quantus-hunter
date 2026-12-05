#!/usr/bin/env python3
"""Torneo de estrategias sobre el universo de 10 activos — criterio único ex-ante.

Recorre TODO el catálogo enumerable (catalog.py + bb_extra2.BB_CATALOG + specs del queue
con ficha causal + los 3 pilotos habilitados) sobre las 10 acciones/ETFs del snapshot
canónico versionado, con el motor corregido (entrada causal, dd mark-to-market diario).

Criterio de ranking: CALMAR NETO único, ex-ante y fijado antes de ver resultados. No se
cambia de métrica según convenga (eso fue lo que tumbó la auditoría estratégica). CAGR,
Sharpe, exposición a caja y n quedan como contexto, nunca como desempate silencioso.

Diseño y convenciones declaradas:
  * Universo u10 = SPY QQQ DIA IWM EFA EEM IEF TLT GLD VNQ (snapshot verificado).
  * Ventana común desde el primer día en que existen los 10 (GLD 2004-11-18) -> comparabilidad.
    Además se reporta full-sample por universo registrado, como contexto explícito.
  * Cartera u10 = capital repartido en 10 sleeves iguales; cada sleeve corre la regla sobre su
    activo y no transfiere con los demás (interpretación honesta de "la misma regla en 10").
    Para momentum/passive/cross el libro lab ya es una cartera nativa: se usa tal cual.
  * Métricas netas a 5 pb por lado (engine.COMMISSION), dd MTM diario al cierre, sin remunerar
    caja (P1-2 abierto): la exposición media a caja se reporta para ver quién se beneficia.
  * Walk-forward W1/W2/W3 con warm-up real: historia completa desde 2000 y evaluación dentro
    de la ventana (no se repite el P1-1 del harness viejo).
  * Bootstrap pareado de bloques de 21 sesiones, 1000 remuestreos, contra la canasta pasiva
    eq-peso de los 10 (lab.diagnose.excess_interval). Diagnóstico retrospectivo condicional a
    la selección: NO es prueba prospectiva.
  * Regla de elegibilidad al ranking principal: n >= 30 trades y dd > 0. Por debajo, fila
    separada "evidencia insuficiente" (mismo criterio que se aplicó al gc10x200 con n=24).

Salida por defecto: cache/ranking_u10_2026-12-05.json (histórico, ventana común desde 2004).
La variante reciente usa --start 2020-01-02 y conserva la historia anterior sólo como warm-up.
No modifica artefactos publicados. Uso: python3 ranking_u10.py [--start YYYY-MM-DD]
"""
import json
import math
import os
import statistics
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import engine
from bb_extra2 import BB_CATALOG, make_fns as make_bb2_fns, run_bb_kind, daily_equity
from catalog import CATALOG
from lab.diagnose import excess_interval
from lab.market import verify as verify_snapshot
from lab.portfolio import simulate, metrics as book_metrics
from lab.registry import PILOTS

UNIVERSE10 = ("SPY", "QQQ", "DIA", "IWM", "EFA", "EEM", "IEF", "TLT", "GLD", "VNQ")
ALL4 = ["SPY", "QQQ", "DIA", "IWM"]
WINDOWS = [("W1 2011-2015", "2011-01-03", "2015-12-31"),
           ("W2 2016-2020", "2016-01-04", "2020-12-31"),
           ("W3 2021-2026", "2021-01-04", "2026-12-04")]
MIN_TRADES = 30          # elegibilidad al ranking principal (declarada ex-ante)
DRAWS = 1000
BLOCK = 21
OUT_JSON = BASE / "cache" / "ranking_u10_2026-12-05.json"


# ------------------------------------------------------------------- datos ----
def canonical_snapshot():
    root = BASE / "data" / "snapshots"
    best = None
    for p in sorted(root.iterdir()):
        if not p.is_dir():
            continue
        try:
            m = verify_snapshot(p)
        except ValueError as e:
            print(f"  snapshot INVÁLIDO {p.name[:16]}: {e}")
            continue
        if best is None or m["through"] > best[1]["through"]:
            best = (p, m)
    if best is None:
        raise SystemExit("No hay snapshots verificables")
    return best


def load_data(snap):
    return {s: engine.load_csv(snap / f"{s}.csv") for s in UNIVERSE10}


def common_start(data):
    """Primer día con barra de los 10 activos (comparabilidad)."""
    return max(rows[0]["date"] for rows in data.values())


# ------------------------------------------------- curvas diarias unificadas --
def sleeve_curve(rows, trades, leverage=1):
    """Curva diaria neta de un sleeve con la convención exacta de engine._mtm_drawdown."""
    filled = [None] * len(rows)
    level = 1.0
    for t in trades:
        entry_equity = level
        for i in range(t["entry_i"], t["exit_i"] + 1):
            if i == t["exit_i"]:
                filled[i] = entry_equity * (1 + t["net"] / 100)
            else:
                ratio = rows[i]["c"] / t["px_in"]
                change = ratio * (1 - engine.COMMISSION) - 1
                filled[i] = entry_equity * (1 + leverage * change) if leverage != 1 \
                    else entry_equity * ratio * (1 - engine.COMMISSION)
        level = entry_equity * (1 + t["net"] / 100)
    carried = 1.0                      # barras fuera de posición: efectivo sin rendimiento
    for i in range(len(rows)):
        if filled[i] is None:
            filled[i] = carried
        else:
            carried = filled[i]
    return filled


def sleeve_curves_engine(spec, data):
    """Curva diaria por activo usando el loop causal del motor corregido."""
    per_trades, _ = engine.run_trades_detailed(spec, data)
    lev = spec.get("leverage", 1)
    return {sym: dict(dates=[r["date"] for r in data[sym]], eq=sleeve_curve(data[sym], trades, lev),
                      trades=trades) for sym, trades in per_trades.items()}


def sleeve_curves_bb(spec, data):
    """Familias bb_extra2 sobre los 10 activos (runner ya migrado a dd MTM)."""
    build = make_bb2_fns(spec)
    curves = {}
    for sym, rows in data.items():
        if len(rows) < 60:
            continue
        buy, ex = build(rows)
        r = run_bb_kind(rows, buy, ex)
        curves[sym] = dict(dates=[x["date"] for x in rows], eq=daily_equity(rows, r["trades"]),
                           trades=r["trades"], dd_frontera=r.get("dd_exit_only"))
    return curves


def portfolio_curve(curves, start):
    """Cartera u10: 10 sleeves iguales normalizados al inicio de la ventana.

    Cada sleeve corre su regla sobre su activo y no transfiere con los demás; antes del
    primer día listado el sleeve vale 1.0 (efectivo implícito). Devuelve fechas, equity y
    retornos diarios alineados para que el bootstrap pareado sea posible.
    """
    syms = [s for s in UNIVERSE10 if s in curves]
    if not syms:
        return None
    cal = sorted({d for s in syms for d in curves[s]["dates"]})
    idx = {s: {d: i for i, d in enumerate(curves[s]["dates"])} for s in syms}
    series = {}
    for s in syms:
        eq, out, last = curves[s]["eq"], [], None
        pos = 0
        for d in cal:
            while pos < len(curves[s]["dates"]) and curves[s]["dates"][pos] <= d:
                last = eq[pos]
                pos += 1
            out.append(last if last is not None else 1.0)
        series[s] = out
    base = {}
    for s in syms:
        base[s] = next((series[s][k] for k, d in enumerate(cal) if d >= start), 1.0) or 1.0
    dates_out, port = [], []
    for k, d in enumerate(cal):
        if d < start:
            continue
        vals = [series[s][k] / base[s] for s in syms]
        dates_out.append(d)
        port.append(sum(vals) / len(vals))
    rets, prev = [], 1.0
    for v in port:
        rets.append(v / prev - 1.0)
        prev = v
    return dict(dates=dates_out, eq=port, rets=rets)


def book_curve(data, rule, start=None, end=None):
    """Libro diario nativo del lab (momentum/passive/cross) como cartera."""
    book = simulate(data, rule, start=start)
    if end:
        book = [r for r in book if r["date"] <= end]
    if not book:
        return None
    first = book[0]["equity"] or 1.0
    return dict(dates=[r["date"] for r in book], eq=[r["equity"] / first for r in book],
                rets=[r["ret"] for r in book], fills=sum(len(r["fills"]) for r in book),
                avg_exposure=round(statistics.fmean(r["exposure"] for r in book), 3))


# ----------------------------------------------------------------- métricas ----
def curve_metrics(eq, rets=None):
    """CAGR/dd/Calmar/Sharpe sobre una curva de equity ya normalizada a 1.0."""
    n = len(eq)
    if n < 2 or eq[-1] <= 0:
        return dict(n=n, cagr=None, dd=None, calmar=None, sharpe=None, total=None)
    years = n / 252.0
    total = (eq[-1] - 1.0) * 100
    cagr = (eq[-1] ** (1 / years) - 1) * 100 if years > 0 else None
    peak, dd = eq[0], 0.0
    for v in eq:
        peak = max(peak, v)
        dd = max(dd, 100 * (1 - v / peak))
    calmar = (cagr / dd) if (cagr is not None and dd > 0) else None
    sharpe = None
    r = rets if rets is not None else [eq[i] / eq[i - 1] - 1 for i in range(1, n)]
    if len(r) > 2:
        sd = statistics.pstdev(r)
        if sd > 0:
            sharpe = statistics.fmean(r) / sd * math.sqrt(252)
    return dict(n=n, total=round(total, 1), cagr=round(cagr, 2) if cagr is not None else None,
                dd=round(dd, 2), calmar=round(calmar, 3) if calmar is not None else None,
                sharpe=round(sharpe, 3) if sharpe is not None else None)


def sleeve_stats(curves):
    """n de trades, exposición media (proxy de caja) y mejor/peor sleeve como contexto."""
    tot = sum(len(c["trades"]) for c in curves.values())
    flat, per_sym = [], {}
    for s, c in curves.items():
        held = set()
        for t in c["trades"]:
            held.update(range(t["entry_i"], t["exit_i"] + 1))
        if c["dates"]:
            flat.append(1 - len(held) / len(c["dates"]))
        m = curve_metrics(c["eq"])
        per_sym[s] = dict(trades=len(c["trades"]), calmar=m.get("calmar"), dd=m.get("dd"), cagr=m.get("cagr"))
    best = max(per_sym.items(), key=lambda kv: (kv[1]["calmar"] is not None, kv[1]["calmar"] or -9)) if per_sym else None
    return dict(trades=tot, avg_cash_exposure=round(statistics.fmean(flat), 3) if flat else None,
                por_activo=per_sym,
                mejor_sleeve=dict(sym=best[0], **{k: best[1][k] for k in ("calmar", "dd", "cagr")}) if best else None)


# ------------------------------------------------------------------ torneo ----
def build_curves(kind, spec_or_rule, data):
    """Curvas por sleeve según el runner. Devuelve (curves|None, book|None)."""
    if kind == "engine":
        return sleeve_curves_engine(spec_or_rule, data), None
    if kind == "bb2":
        return sleeve_curves_bb(spec_or_rule, data), None
    return None, spec_or_rule["rule"]


def evaluate(name, kind, payload, data, start, source, passive=None):
    """Evalúa una estrategia: ventana común u10, bootstrap pareado y WF con warm-up."""
    row = dict(nombre=name, fuente=source, tipo=kind)
    curves, rule = build_curves(kind, payload, data)
    # Reglas lab: correr sobre SU universo registrado (no sobre los 10 por defecto).
    uni = payload.get("universe") if kind == "lab" else None
    if uni and len(uni) < len(data):
        data = {s: data[s] for s in uni if s in data}

    if kind == "lab":
        port = book_curve(data, rule, start=start)
        row["stats"] = dict(trades=port["fills"], avg_exposure=port["avg_exposure"])
    else:
        port = portfolio_curve(curves, start)
        row["stats"] = sleeve_stats(curves)

    m = curve_metrics(port["eq"], port["rets"]) if port else None
    row["u10_comun"] = m
    row["elegible_ranking"] = bool(m and m.get("calmar") is not None
                                   and (row["stats"].get("trades") or 0) >= MIN_TRADES)

    # Bootstrap pareado de bloques contra la canasta pasiva eq-peso de los 10.
    if passive is None:
        passive = book_curve(data, dict(kind="passive"), start=start)
    row["bootstrap_vs_pasiva"] = _bootstrap(port, passive)

    # Walk-forward con warm-up real: historia completa desde 2000, evaluación dentro de la ventana.
    wf = {}
    for wname, w0, w1 in WINDOWS:
        if kind == "lab":
            b = book_curve(data, rule, start=w0, end=w1)
            wf[wname] = curve_metrics(b["eq"], b["rets"]) if b else None
        else:
            c2 = build_curves(kind, payload, data)[0]
            p2 = portfolio_curve(c2, w0)
            sub_eq = [v for d, v in zip(p2["dates"], p2["eq"]) if d <= w1]
            sub_ret = [p2["rets"][i] for i, d in enumerate(p2["dates"]) if d <= w1]
            wf[wname] = curve_metrics(sub_eq, sub_ret) if sub_eq else None
    row["walkforward_warmup"] = wf
    return row


def _as_book(passive):
    """Reconstruye filas de libro para excess_interval (necesita date/ret)."""
    return [dict(date=d, ret=r) for d, r in zip(passive["dates"], passive["rets"])]


def _bootstrap(port, passive):
    """CI pareado de bloques de 21 sesiones del exceso de CAGR vs la canasta pasiva u10.

    Diagnóstico retrospectivo condicional a la selección: no es prueba prospectiva.
    """
    if not passive or port["dates"] != passive["dates"]:
        return dict(error="calendario distinto al pasivo")
    rows = [dict(date=d, ret=r) for d, r in zip(port["dates"], port["rets"])]
    try:
        lo, hi = excess_interval(rows, _as_book(passive), draws=DRAWS, block=BLOCK)
        return dict(ci=[round(lo, 4), round(hi, 4)], significativo=bool(lo > 0))
    except ValueError as e:
        return dict(error=str(e))


def main(start_override=None):
    snap, manifest = canonical_snapshot()
    print(f"Snapshot canónico: {snap.name[:16]}… through {manifest['through']}")
    data = load_data(snap)
    start = common_start(data) if start_override is None else start_override
    # La historia previa a `start` se conserva en memoria sólo como warm-up causal para
    # indicadores. Las métricas de la cartera y del benchmark empiezan en `start`.
    print(f"Ventana evaluada u10 desde {start} (historia anterior: sólo warm-up)\n")

    # Canasta pasiva eq-peso de referencia (benchmark del bootstrap y del ranking).
    passive_book = book_curve(data, dict(kind="passive"), start=start)
    pm = curve_metrics(passive_book["eq"], passive_book["rets"])
    print(f"Referencia pasiva eq-peso u10: CAGR {pm['cagr']}% dd {pm['dd']}% Calmar {pm['calmar']}\n")

    results = dict(fecha="2026-12-05", snapshot=dict(hash=snap.name, through=manifest["through"]),
                   ventana_comun_desde=start, criterio="Calmar neto (único, ex-ante)",
                   comision_pb_lado=engine.COMMISSION * 10000, min_trades_elegibilidad=MIN_TRADES,
                   referencia_pasiva_u10=pm, estrategias={})
    results["_pasivo_dates"] = len(passive_book["dates"])

    # --- 1. catalog.py (specs de engine + familias bb embebidas) ---
    for name, spec in CATALOG.items():
        if "kind_bb2" in spec:
            results["estrategias"][name] = evaluate(name, "bb2", spec["kind_bb2"], data, start, "catalog.py(kind_bb2)", passive=passive_book)
        elif "kind_bb" in spec:
            continue  # familia bb v1 sin runner dedicado en este torneo; se reporta como pendiente
        else:
            s = dict(spec)
            s.setdefault("universe", list(UNIVERSE10))
            results["estrategias"][name] = evaluate(name, "engine", s, data, start, "catalog.py", passive=passive_book)
        print(f"  catalog: {name}")

    # --- 2. bb_extra2.BB_CATALOG (deduplicado contra el catálogo) ---
    for name, spec in BB_CATALOG.items():
        if name in results["estrategias"]:
            continue
        results["estrategias"][name] = evaluate(name, "bb2", spec, data, start, "bb_extra2.py", passive=passive_book)
        print(f"  bb2: {name}")

    # --- 3. specs del queue con ficha causal (excluye same_close y duplicados) ---
    queue = json.loads((BASE / "cache" / "queue.json").read_text())
    seen_specs = set()
    for name, item in queue.items():
        if not isinstance(item, dict) or not item.get("spec"):
            continue
        spec = item["spec"]
        if spec.get("entry", "next_open") != "next_open":
            results["estrategias"].setdefault(name, dict(nombre=name, fuente="queue.json", tipo="excluida",
                                                         motivo="entrada same_close: no causal (pendiente de especificación)"))
            continue
        key = json.dumps({k: spec.get(k) for k in ("universe", "filter", "setup", "exit", "sl", "side")}, sort_keys=True)
        if key in seen_specs:
            continue
        seen_specs.add(key)
        s = dict(spec)
        s.setdefault("universe", list(UNIVERSE10))
        results["estrategias"][name] = evaluate(name, "engine", s, data, start, "queue.json", passive=passive_book)
        print(f"  queue: {name[:60]}")

    # --- 4. pilotos habilitados (regla lab) ---
    for pname, (fam, syms, rule) in PILOTS.items():
        if rule.get("kind") == "cross":
            # El cruce del piloto es una regla de régimen por activo: se aplica a cada uno de
            # los 10 como sleeve independiente (equivalente a las demás reglas del torneo).
            for sym in UNIVERSE10:
                try:
                    b = book_curve({sym: data[sym]}, rule, start=start)
                except ValueError as e:
                    print(f"  piloto {pname}/{sym}: omitido ({e})")
                    continue
                if not b or len(b["eq"]) < 2:
                    continue
                m = curve_metrics(b["eq"], b["rets"])
                key = f"piloto::{pname}@{sym}"
                results["estrategias"][key] = dict(
                    nombre=key, fuente=f"lab/registry.py ({fam}, cruce por activo)", tipo="lab_sleeve",
                    u10_comun=m, stats=dict(trades=b["fills"], avg_exposure=None),
                    elegible_ranking=bool(m.get("calmar") is not None and b["fills"] >= MIN_TRADES),
                    bootstrap_vs_pasiva=dict(error="sleeve de un activo: calendario distinto al pasivo u10"),
                    walkforward_warmup={})
                print(f"  piloto sleeve: {pname}@{sym} calmar={m.get('calmar')} trades={b['fills']}")
            continue
        results["estrategias"][f"piloto::{pname}"] = evaluate(
            f"piloto::{pname}", "lab", dict(rule=rule, fills=None, universe=list(syms)), data, start,
            f"lab/registry.py ({fam}, universo={','.join(syms)})", passive=passive_book)
        print(f"  piloto: {pname}")

    out_json = OUT_JSON if start_override is None else BASE / "cache" / f"ranking_u10_desde_{start_override}.json"
    out_json.write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str))
    print(f"\nEscrito {out_json.relative_to(BASE)} con {len(results['estrategias'])} estrategias")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Torneo u10 por Calmar neto; --start fija la ventana evaluada y conserva historia anterior sólo como warm-up.")
    parser.add_argument("--start", help="fecha inicial de evaluación (YYYY-MM-DD); ejemplo: 2020-01-02")
    args = parser.parse_args()
    main(args.start)