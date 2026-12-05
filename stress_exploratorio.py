#!/usr/bin/env python3
"""Estudio exploratorio de indicadores de estrés causales sobre el universo u10.

Objetivo: diagnóstico honesto ANTES de construir cualquier regla de salida. No optimiza
umbrales mirando las crisis; usa umbrales razonables predefinidos y reporta sensibilidad,
lag (cuánto tarde confirma) y falsos positivos (días en alerta fuera de crisis).

Indicadores (todos causales: sólo información hasta el cierre del día i):
  dd_bench      Drawdown mark-to-market del benchmark eq-peso u10 desde su máximo.
  vol21          Volatilidad realizada 21 sesiones (annualizada) del retorno del benchmark.
  breadth_sma    Fracción de los 10 activos que cierran por debajo de su SMA200.
  corr_media     Correlación media pairwise de retornos diarios 63d entre los 10 activos.
  credit_proxy   Spread defensivo: rendimiento relativo GLD/IEF vs QQQ (flight to quality).

Convenciones:
  - Señal al cierre del día i, ejecutable en la apertura i+1 (nunca dentro del mismo día).
  - Umbrales predefinidos sin mirar las crisis; se reporta sensibilidad ±.
  - Crisis de referencia: 2008-09 (GFC), 2011 (Euro), 2018Q4, 2020 (pandemia), 2022 (tasas).

Uso: python3 stress_exploratorio.py
"""
import json
import math
from pathlib import Path
from statistics import mean, stdev

import engine
from lab.market import ROOT

SNAP = ROOT/'data/snapshots/104029214aacce3415ccab88707b0fc6f5978b60f854d240f51e11ccd096d672'
UNIVERSE = ['SPY','QQQ','DIA','IWM','EFA','EEM','IEF','TLT','GLD','VNQ']

# Umbrales predefinidos (NO elegidos mirando las crisis). Elegidos por convención de mercado:
# dd 10%/15%/20% son niveles estándar de corrección/bear; vol 15%/20% anualizada; breadth 70%/80%;
# corr 63d > 0.9 indica contagio extremo.
THRESHOLDS = dict(dd=[0.10,0.15,0.20], vol=[0.15,0.20], breadth=[0.70,0.80], corr=[0.85,0.90])

# Episodios de estrés conocidos (fechas aproximadas de máximo local a fondo). Se usan sólo para
# etiquetar el diagnóstico posterior, no para calibrar nada.
EPISODES = {
    'GFC 2008-09':      ('2008-09-15','2009-03-09'),
    'Euro 2011':        ('2011-04-20','2011-10-04'),
    'Q4 2018':          ('2018-10-01','2018-12-24'),
    'Pandemia 2020':    ('2020-02-19','2020-03-23'),
    'Tasas 2022':       ('2022-01-03','2022-10-12'),
}


def load():
    data = {s: engine.load_csv(SNAP/f'{s}.csv') for s in UNIVERSE}
    # Alinear por fecha común (unión) para el benchmark eq-peso.
    dates = sorted(set.union(*(set(r['date'] for r in rows) for rows in data.values())))
    series = {s: {r['date']: r for r in rows} for s, rows in data.items()}
    return data, series, dates


def passive_benchmark(series, dates):
    """Libro eq-peso u10 en unidades de total-return (reinvertido, sin costes) para medir dd/vol."""
    units = {s: None for s in UNIVERSE}
    value_prev = None
    out = []  # (date, equity_indexed, ret)
    started = False
    for d in dates:
        bars = {s: series[s][d] for s in UNIVERSE if d in series[s]}
        if len(bars) < len(UNIVERSE):
            continue
        if not started:
            units = {s: 1.0/len(UNIVERSE)/r['c'] for s, r in bars.items()}
            started = True
        value = sum(units[s]*bars[s]['c'] for s in UNIVERSE) + (len(UNIVERSE)-len(bars))/len(UNIVERSE)
        ret = 0. if value_prev is None else value/value_prev - 1
        out.append((d, value, ret))
        value_prev = value
    return out


def sma(closes, n):
    out = [None]*len(closes); s = 0.
    for i, c in enumerate(closes):
        s += c
        if i >= n: s -= closes[i-n]
        if i >= n-1: out[i] = s/n
    return out


def indicators(data, series, dates):
    """Devuelve por fecha: dd_bench, vol21, breadth_sma, corr_media. Todos causales."""
    bench = passive_benchmark(series, dates)
    bdates = [b[0] for b in bench]
    brets = [b[2] for b in bench]
    beq = [b[1] for b in bench]

    # Drawdown del benchmark (MTM al cierre).
    peak = -1e18; dd = {}
    for d, v, _ in bench:
        peak = max(peak, v); dd[d] = 1 - v/peak

    # Vol realizada 21d anualizada.
    vol21 = {}
    for i, d in enumerate(bdates):
        if i < 21: vol21[d] = None; continue
        window = brets[i-20:i+1]
        vol21[d] = stdev(window)*math.sqrt(252)

    # Breadth: fracción bajo SMA200 (usa cierres propios de cada activo).
    closes = {s: [r['c'] for r in data[s]] for s in UNIVERSE}
    smas = {s: sma(closes[s], 200) for s in UNIVERSE}
    date_index = {s: {r['date']: i for i, r in enumerate(data[s])} for s in UNIVERSE}
    breadth = {}
    for d in bdates:
        below = tot = 0
        for s in UNIVERSE:
            i = date_index[s].get(d)
            if i is None or smas[s][i] is None: continue
            tot += 1; below += closes[s][i] < smas[s][i]
        breadth[d] = below/tot if tot else None

    # Correlación media pairwise 63d de retornos diarios.
    rets = {s: {} for s in UNIVERSE}
    for s in UNIVERSE:
        rows = data[s]
        for i in range(1, len(rows)):
            rets[s][rows[i]['date']] = rows[i]['c']/rows[i-1]['c'] - 1
    corr = {}
    common = sorted(set.intersection(*(set(rets[s]) for s in UNIVERSE)))
    pos = {d: i for i, d in enumerate(common)}
    for j, d in enumerate(common):
        if j < 63: corr[d] = None; continue
        # matriz de retornos 63x10
        window = [d2 for d2 in common[j-62:j+1]]
        cols = [[rets[s][d2] for d2 in window] for s in UNIVERSE]
        n = len(window)
        mus = [mean(c) for c in cols]
        sds = [stdev(c) or 1e-12 for c in cols]
        vals = []
        for a in range(len(UNIVERSE)):
            for b in range(a+1, len(UNIVERSE)):
                cov = sum((cols[a][k]-mus[a])*(cols[b][k]-mus[b]) for k in range(n))/(n-1)
                vals.append(cov/(sds[a]*sds[b]))
        corr[d] = mean(vals)

    # Unir por fecha del benchmark.
    out = []
    for d, v, r in bench:
        out.append(dict(date=d, eq=v, ret=r, dd=dd[d], vol21=vol21.get(d),
                        breadth=breadth.get(d), corr=corr.get(d)))
    return out


def episode_lag(rows, key, threshold):
    """Para cada episodio: día en que el indicador cruza el umbral por primera vez dentro o tras
    el inicio, y días que pasa en alerta total (suma de días sobre umbral)."""
    res = {}
    for name, (start, end) in EPISODES.items():
        first_alert = None; alert_days = 0; pre_crisis_alerts = 0
        started = False
        for row in rows:
            v = row[key]
            if v is None: continue
            over = v >= threshold
            if row['date'] < start:
                if over: pre_crisis_alerts += 1
                continue
            if over:
                alert_days += 1
                if first_alert is None: first_alert = row['date']
        res[name] = dict(first_alert=first_alert, alert_days=alert_days,
                         pre_crisis_alerts=pre_crisis_alerts)
    return res


def main():
    data, series, dates = load()
    rows = indicators(data, series, dates)
    print(f"Sesiones benchmark: {len(rows)}  ({rows[0]['date']} → {rows[-1]['date']})")

    # Estado actual de cada indicador.
    last = rows[-1]
    print("\n=== Estado al último cierre ===")
    for k in ('dd','vol21','breadth','corr'):
        v = last[k]
        print(f"  {k:8s} {v:.4f}" if v is not None else f"  {k:8s} n/a")

    # Diagnóstico por episodio para dd y vol (los más interpretables).
    print("\n=== Lag y falsos positivos por indicador ===")
    for key, thrs in (('dd', THRESHOLDS['dd']), ('vol21', THRESHOLDS['vol']),
                      ('breadth', THRESHOLDS['breadth']), ('corr', THRESHOLDS['corr'])):
        for t in thrs:
            ep = episode_lag(rows, key, t)
            print(f"\n-- {key} >= {t:.2f} --")
            for name, r in ep.items():
                fa = r['first_alert'] or 'nunca'
                print(f"   {name:16s} primera alerta {fa}  días en alerta {r['alert_days']:4d}  "
                      f"falsos positivos previos {r['pre_crisis_alerts']}")

    # Guardar serie completa para análisis posterior.
    out = ROOT/'cache/stress_indicators_2026-12-05.json'
    out.write_text(json.dumps(dict(universe=UNIVERSE, thresholds=THRESHOLDS,
                                   episodes=EPISODES, rows=rows), indent=1))
    print(f"\nSerie guardada en {out.relative_to(ROOT)}")


if __name__ == '__main__':
    main()
