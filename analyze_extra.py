#!/usr/bin/env python3
"""Análisis complementario: stress por terciles, sangría sin stop en el colapso real (VIX),
correlación cross-ETF de una misma regla (diversificación all4), t-stat por década."""
import json, os, sys, math
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
TR = json.load(open(os.path.join(BASE, "cache", "robustez_trades.json")))


def eq(trades):
    e = 1.0
    for t in trades:
        e *= (1 + t['net']/100)
    return (e-1)*100


def wr(ts):
    return 100.0*sum(1 for t in ts if t['gross'] > 0)/len(ts) if ts else None


def avg(ts):
    return sum(t['net'] for t in ts)/len(ts) if ts else None


def tstat(ts):
    if len(ts) < 3:
        return None
    xs = [t['net'] for t in ts]
    m = sum(xs)/len(xs)
    sd = math.sqrt(sum((x-m)**2 for x in xs)/(len(xs)-1))
    return m/(sd/math.sqrt(len(xs))) if sd else None


# terciles de vol (por trade, sobre el pool conjunto de todas las estrategias)
allvols = sorted(t['vol20'] for ts in TR.values() for t in ts if t['vol20'] is not None)
q1 = allvols[len(allvols)//3]; q2 = allvols[2*len(allvols)//3]
print(f"terciles vol20: Q1<{q1:.1f}%  Q2 {q1:.1f}-{q2:.1f}%  Q3>{q2:.1f}%")

print("\n== WR y net/trade por TERCIL de vol realizada (todas las estrategias) ==")
for name, ts in TR.items():
    row = []
    for tag, sel in (("Q1", lambda v: v < q1), ("Q2", lambda v: q1 <= v < q2), ("Q3", lambda v: v >= q2)):
        g = [t for t in ts if t['vol20'] is not None and sel(t['vol20'])]
        row.append(f"{tag} n={len(g):4d} wr={(wr(g) or 0):5.1f}% avg={avg(g):+.3f}%")
    print(f"{name:36s} " + " | ".join(row))

# ---- stress EXTREMO: vol20 > 35% (equivalente VIX pánico) y la ventana de colapso real feb-mar 2020
print("\n== STRESS EXTREMO vol20>35% ==")
for name, ts in TR.items():
    g = [t for t in ts if (t['vol20'] or 0) > 35]
    if not g:
        print(f"{name:36s} sin trades"); continue
    srt = sorted(g, key=lambda t: t['net'])
    worst10 = sum(t['net'] for t in srt[:max(1, len(srt)//10)])
    print(f"{name:36s} n={len(g):4d} wr={(wr(g) or 0):5.1f}% avg={avg(g):+.3f}% geo={eq(g):+8.1f}% "
          f"peor10%Σ={worst10:+7.1f}%p peor_trade={srt[0]['net']:+.1f}%")

print("\n== TODAS las estrategias en feb-mar 2020 con vol20>35 (colapso real) ==")
tot = defaultdict(list)
for name, ts in TR.items():
    g = [t for t in ts if t['sig_date'][:7] in ('2020-02', '2020-03') and (t['vol20'] or 0) > 35]
    tot[name] = g
    print(f"{name:36s} n={len(g):3d} wr={(wr(g) if g else 0) or 0:5.1f}% P&L_geo_simple={eq(g):+7.1f}%")

# ---- diversificación falsa all4: correlación cross-ETF de la misma regla, y P&L por símbolo en crisis
print("\n== DIVERSIFICACIÓN all4: P&L por SÍMBOLO en cada crisis (reglas all4) ==")
ALL4S = ["sma200_pullback_3down (all4)", "rsi2_all4_sl3_tp6", "willr5_all4 (lowest_close5)"]
for wname in ("2008-09", "2020feb-mar", "2022"):
    print(f"\n### {wname}")
    for name in ALL4S:
        if wname == "2020feb-mar":
            g = [t for t in TR[name] if t['sig_date'][:7] in ('2020-02', '2020-03')]
        else:
            ys = range(2008, 2010) if wname == "2008-09" else {2022}
            g = [t for t in TR[name] if int(t['sig_date'][:4]) in ys]
        cells = []
        for sym in ("SPY", "QQQ", "DIA", "IWM"):
            s = [t for t in g if t['sym'] == sym]
            cells.append(f"{sym}: n{len(s)} {eq(s):+.1f}% wr{(wr(s) or 0):.0f}")
        # ¿todos los símbolos pierden? (correlación perfecta en crisis)
        per = [eq([t for t in g if t['sym'] == sym]) for sym in ("SPY", "QQQ", "DIA", "IWM") if any(t['sym'] == sym for t in g)]
        allneg = all(v < 0 for v in per) and len(per) > 1
        print(f"{name:36s} " + " | ".join(cells) + ("  <-- TODOS EN PÉRDIDA" if allneg else ""))

# correlación cross-ETF de retornos por trade (misma regla, pares de ETFs): alineado por mes comú
print("\n== CORRELACIÓN CROSS-ETF (regla willr5_all4, retornos mensuales agregados por símbolo) ==")
by = defaultdict(lambda: defaultdict(list))
for t in TR["willr5_all4 (lowest_close5)"]:
    by[t['sym']][t['sig_date'][:7]].append(math.log(1+t['net']/100))
months = sorted(set().union(*[set(v) for v in by.values()]))
mret = {s: [math.fsum(by[s].get(m, [0.0]))*100 for m in months] for s in ("SPY", "QQQ", "DIA", "IWM")}


def pearson(x, y):
    n = len(x); mx = sum(x)/n; my = sum(y)/n
    sxy = sum((a-mx)*(b-my) for a, b in zip(x, y))
    sx = math.sqrt(sum((a-mx)**2 for a in x)); sy = math.sqrt(sum((b-my)**2 for b in y))
    return sxy/(sx*sy) if sx and sy else float('nan')


import itertools
for a, b in itertools.combinations(("SPY", "QQQ", "DIA", "IWM"), 2):
    print(f"corr({a},{b}) mensual = {pearson(mret[a], mret[b]):+.2f}")

# ---- t-stats del edge por década (RSI2 y WilliamsR5)
print("\n== T-STAT del net/trade por década ==")
for name in ("rsi2_below_10 (SPY)", "willr5_qqq (lowest_close5)", "cutler_rsi3_qqq", "dip_2down_above200 (SPY)"):
    cells = []
    for d in ((2000, 2009), (2010, 2019), (2020, 2026)):
        g = [t for t in TR[name] if d[0] <= int(t['sig_date'][:4]) <= d[1]]
        ts_ = tstat(g)
        cells.append(f"{d[0]}s n={len(g):3d} avg={avg(g):+.3f}% t={ts_:+.2f}" if g else f"{d[0]}s -")
    # pre/post 2015
    pre = [t for t in TR[name] if int(t['sig_date'][:4]) < 2016]
    post = [t for t in TR[name] if int(t['sig_date'][:4]) >= 2016]
    # Welch t-test de diferencia de medias
    def mean_sd(xs):
        m = sum(xs)/len(xs); sd = math.sqrt(sum((x-m)**2 for x in xs)/(len(xs)-1)); return m, sd
    m1, s1 = mean_sd([t['net'] for t in pre]); m2, s2 = mean_sd([t['net'] for t in post])
    se = math.sqrt(s1**2/len(pre) + s2**2/len(post))
    print(f"{name:36s} " + " | ".join(cells) + f"  || pre16 avg={m1:+.3f}% n={len(pre)} vs post16 avg={m2:+.3f}% n={len(post)} Welch_t={(m1-m2)/se:+.2f}")

# ---- años sin operación / exposición anual (días en mercado aprox)
print("\n== DÍAS EN MERCADO POR AÑO (suma de días entrada→salida por símbolo; 4 ETFs máx ~504) ==")
from engine import load_universe
data = load_universe()
idxof = {s: {r['date']: k for k, r in enumerate(rows)} for s, rows in data.items()}
for name in TR:
    days = defaultdict(int)
    for t in TR[name]:
        i0 = idxof[t['sym']][t['entry']]; i1 = idxof[t['sym']][t['exit']]
        y = int(t['sig_date'][:4])
        days[y] += (i1-i0+1)
    print(f"{name:36s} " + " ".join(f"{y%100}:{days.get(y,0)}" for y in range(2000, 2027)))
