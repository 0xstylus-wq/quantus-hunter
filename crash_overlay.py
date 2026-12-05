#!/usr/bin/env python3
"""Overlay de estrés preregistrado aplicado a las estrategias tops del torneo u10.

Pregunta: ¿cuánto rendirían nuestras mejores estrategias si ante una señal de crisis
pasáramos a caja? Se compara cada estrategia base contra su versión con overlay, sobre la
misma cartera u10 y ventana común desde 2004-11-18, con bootstrap pareado del exceso.

PREREGISTRO (fijado ANTES de correr; umbrales por convención, no elegidos mirando crisis):
  Señal de estrés (cualquiera dispara a caja):
    - breadth >= 0.80  (>= 8 de 10 activos bajo su SMA200)
    - dd_bench  >= 0.15 (drawdown MTM del benchmark eq-peso u10 desde su máximo)
  Histéresis para volver a invertir (AMBAS condiciones):
    - breadth <= 0.60
    - dd_bench  <= 0.10
  Ejecución: señal al cierre i, posición efectiva en la apertura i+1 (causal).
  El overlay se aplica sobre la curva de equity YA neta de la estrategia base: en alerta, el
  valor se congela (efectivo sin rendimiento); fuera de alerta, sigue la curva base.

Estrategias base: tops por Calmar neto del ranking histórico u10, EXCLUYENDO el proxy
WilliamsR5 QQQ (ya debunked como lowest_close, no Williams %R auténtico).

Reutiliza la maquinaria de curvas de ranking_u10.py para que la comparación sea exacta.
Uso: python3 crash_overlay.py
"""
import json
import math
import statistics
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import engine
import ranking_u10 as R
from lab.diagnose import excess_interval, calmar_interval
from lab.market import verify as verify_snapshot

UNIVERSE10 = R.UNIVERSE10
START = "2004-11-18"          # ventana común u10 (GLD inception)
DRAWS, BLOCK = 1000, 21

# --- Preregistro del overlay (ver docstring) ---
BREADTH_ENTER, DD_ENTER = 0.80, 0.15
BREADTH_EXIT, DD_EXIT = 0.60, 0.10


def sma(closes, n):
    out = [None]*len(closes); s = 0.
    for i, c in enumerate(closes):
        s += c
        if i >= n: s -= closes[i-n]
        if i >= n-1: out[i] = s/n
    return out


def stress_signals(data):
    """Breadth bajo SMA200 y dd del benchmark eq-peso u10, por fecha, causales."""
    dates = sorted(set.union(*(set(r['date'] for r in rows) for rows in data.values())))
    series = {s: {r['date']: r for r in rows} for s, rows in data.items()}
    units = None; peak = -1e18; started = False
    bench = {}
    for d in dates:
        bars = {s: series[s][d] for s in UNIVERSE10 if d in series[s]}
        if len(bars) < len(UNIVERSE10): continue
        if not started:
            units = {s: 1.0/len(UNIVERSE10)/r['c'] for s, r in bars.items()}; started = True
        value = sum(units[s]*bars[s]['c'] for s in UNIVERSE10)
        peak = max(peak, value)
        bench[d] = 1 - value/peak

    closes = {s: [r['c'] for r in data[s]] for s in UNIVERSE10}
    smas = {s: sma(closes[s], 200) for s in UNIVERSE10}
    date_index = {s: {r['date']: i for i, r in enumerate(data[s])} for s in UNIVERSE10}
    signals = {}
    for d, dd in bench.items():
        below = tot = 0
        for s in UNIVERSE10:
            i = date_index[s].get(d)
            if i is None or smas[s][i] is None: continue
            tot += 1; below += closes[s][i] < smas[s][i]
        signals[d] = dict(dd=dd, breadth=(below/tot if tot else None))
    return signals


def overlay_state(signals, dates):
    """True=en alerta (caja), False=invertido. Con histéresis preregistrada."""
    state = False; out = {}
    for d in dates:
        sig = signals.get(d)
        if sig is None or sig['breadth'] is None:
            out[d] = state; continue
        b, dd = sig['breadth'], sig['dd']
        if not state and (b >= BREADTH_ENTER or dd >= DD_ENTER):
            state = True
        elif state and (b <= BREADTH_EXIT and dd <= DD_EXIT):
            state = False
        out[d] = state
    return out


def apply_overlay(port, overlay):
    """En alerta el equity se congela (efectivo sin rendimiento); fuera sigue la base."""
    eq = list(port['eq']); rets = list(port['rets'])
    dates = port['dates']; i = 0; n = len(eq)
    while i < n:
        if overlay.get(dates[i], False):
            j = i
            while j < n and overlay.get(dates[j], False): j += 1
            level = eq[i-1] if i > 0 else 1.0
            for k in range(i, j):
                eq[k] = level; rets[k] = 0.0
            i = j
        else:
            i += 1
    return dict(dates=dates, eq=eq, rets=rets)


def bootstrap_paired(base_port, over_port):
    """Bootstrap pareado de CAGR (exceso) y de Calmar/dd (exceso + reducción de dd).

    A = overlay, B = base. calmar_significativo=True significa que el overlay mejora el Calmar;
    dd_reduction_significativo=True significa que el overlay reduce el drawdown de forma medible.
    """
    rows_b = [dict(date=d, ret=r) for d, r in zip(base_port['dates'], base_port['rets'])]
    rows_o = [dict(date=d, ret=r) for d, r in zip(over_port['dates'], over_port['rets'])]
    out = {}
    try:
        lo, hi = excess_interval(rows_o, rows_b, draws=DRAWS, block=BLOCK)
        out['cagr_ci'] = [round(lo,4), round(hi,4)]
        out['cagr_significativo'] = bool(lo > 0)
    except ValueError as e:
        out['cagr_error'] = str(e)
    try:
        cm = calmar_interval(rows_o, rows_b, draws=DRAWS, block=BLOCK)
        out['calmar_ci'] = [round(x,4) for x in cm['calmar_ci']]
        out['calmar_significativo'] = cm['calmar_significativo']
        out['dd_reduction_ci'] = [round(x,4) for x in cm['dd_reduction_ci']]
        out['dd_reduction_significativo'] = cm['dd_reduction_significativo']
    except ValueError as e:
        out['calmar_error'] = str(e)
    return out


def resolve_port(row, data):
    """Reconstruye la curva de cartera u10 de una estrategia del ranking usando R.*."""
    name, tipo = row['nombre'], row.get('tipo')
    if tipo == 'engine':
        # Buscar el spec: catalog.py primero, luego queue.json.
        if name in R.CATALOG:
            spec = dict(R.CATALOG[name]); spec.setdefault('universe', list(UNIVERSE10))
        else:
            queue = json.loads((BASE/'cache/queue.json').read_text())
            item = queue.get(name)
            if not item or not item.get('spec'): raise ValueError(f'no spec for {name}')
            spec = dict(item['spec']); spec.setdefault('universe', list(UNIVERSE10))
        curves = R.sleeve_curves_engine(spec, data)
        return R.portfolio_curve(curves, START)
    if tipo == 'bb2':
        spec = R.BB_CATALOG[name]
        curves = R.sleeve_curves_bb(spec, data)
        return R.portfolio_curve(curves, START)
    if tipo == 'lab_sleeve':
        # piloto::gc10x200_spy_deathcross@SYM -> cross rule sobre ese símbolo.
        sym = name.split('@')[-1]
        pname = name.split('::')[1].split('@')[0]
        fam, syms, rule = R.PILOTS[pname]
        book = R.book_curve({sym: data[sym]}, rule, start=START)
        return dict(dates=book['dates'], eq=book['eq'], rets=book['rets'])
    raise ValueError(f'tipo desconocido {tipo}')


def top_strategies(exclude_williams=True):
    r = json.load(open(BASE/'cache/ranking_u10_2026-12-05.json'))
    E = r['estrategias']
    rows = [v for v in E.values() if v.get('u10_comun') and v.get('elegible_ranking')]
    rows.sort(key=lambda v: -(v['u10_comun']['calmar'] or -99))
    out = []
    for v in rows:
        if exclude_williams and 'WilliamsR5 QQQ low-close' in v['nombre']:
            continue
        out.append(v)
        if len(out) >= 6: break
    return out


def main():
    snap_dir = BASE/'data/snapshots/104029214aacce3415ccab88707b0fc6f5978b60f854d240f51e11ccd096d672'
    manifest = verify_snapshot(snap_dir)
    print(f"Snapshot: {snap_dir.name[:16]}… through {manifest['through']}")
    data = R.load_data(snap_dir)
    signals = stress_signals(data)
    cal = sorted(signals)
    overlay = overlay_state(signals, cal)
    alert_days = sum(overlay.values())
    print(f"Ventana {cal[0]} → {cal[-1]}: {alert_days} días en alerta ({alert_days/len(cal):.1%})")
    print(f"  entrar: breadth>={BREADTH_ENTER} o dd>={DD_ENTER}; salir: breadth<={BREADTH_EXIT} y dd<={DD_EXIT}")

    passive = R.book_curve(data, dict(kind='passive'), start=START)
    passive_over = apply_overlay(passive, overlay)

    results = []
    for v in top_strategies():
        name = v['nombre']
        try:
            base_port = resolve_port(v, data)
        except Exception as e:
            print(f"  OMIT {name}: {e}"); continue
        over_port = apply_overlay(base_port, overlay)
        mb = R.curve_metrics(base_port['eq'], base_port['rets'])
        mo = R.curve_metrics(over_port['eq'], over_port['rets'])
        bs = bootstrap_paired(base_port, over_port)
        results.append(dict(nombre=name, tipo=v.get('tipo'), base=mb, overlay=mo, bootstrap_overlay_vs_base=bs))
        print(f"\n{name} [{v.get('tipo')}]")
        print(f"  base   : CAGR {mb['cagr']}% dd {mb['dd']}% Calmar {mb['calmar']} Sharpe {mb['sharpe']}")
        print(f"  overlay: CAGR {mo['cagr']}% dd {mo['dd']}% Calmar {mo['calmar']} Sharpe {mo['sharpe']}")
        cci = bs.get('cagr_ci'); cdis = f"[{cci[0]*100:+.1f}, {cci[1]*100:+.1f}] pp" if cci else bs.get('cagr_error')
        print(f"  bootstrap CAGR excess (over-base): {cdis} sig={bs.get('cagr_significativo')}")
        kci = bs.get('calmar_ci'); dci = bs.get('dd_reduction_ci')
        if kci:
            print(f"  bootstrap Calmar excess (over-base): [{kci[0]:+.3f}, {kci[1]:+.3f}] sig={bs.get('calmar_significativo')}")
            print(f"  bootstrap dd reduction (base-over): [{dci[0]*100:+.2f}, {dci[1]*100:+.2f}] pp sig={bs.get('dd_reduction_significativo')}")

    mp = R.curve_metrics(passive['eq'], passive['rets'])
    mpo = R.curve_metrics(passive_over['eq'], passive_over['rets'])
    bp = bootstrap_paired(passive, passive_over)
    print(f"\npasivo u10 (referencia)")
    print(f"  base   : CAGR {mp['cagr']}% dd {mp['dd']}% Calmar {mp['calmar']}")
    print(f"  overlay: CAGR {mpo['cagr']}% dd {mpo['dd']}% Calmar {mpo['calmar']}")
    kci = bp.get('calmar_ci'); dci = bp.get('dd_reduction_ci')
    if kci:
        print(f"  bootstrap Calmar excess (over-base): [{kci[0]:+.3f}, {kci[1]:+.3f}] sig={bp.get('calmar_significativo')}")
        print(f"  bootstrap dd reduction (base-over): [{dci[0]*100:+.2f}, {dci[1]*100:+.2f}] pp sig={bp.get('dd_reduction_significativo')}")

    out = BASE/'cache/crash_overlay_2026-12-05.json'
    out.write_text(json.dumps(dict(
        preregistro=dict(breadth_enter=BREADTH_ENTER, dd_enter=DD_ENTER,
                         breadth_exit=BREADTH_EXIT, dd_exit=DD_EXIT, start=START),
        alert_days=alert_days, ventana=[cal[0], cal[-1]],
        pasivo=dict(base=mp, overlay=mpo, bootstrap=bp), estrategias=results), indent=1))
    print(f"\nGuardado en {out.relative_to(BASE)}")


if __name__ == '__main__':
    main()
