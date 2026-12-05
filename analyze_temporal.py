#!/usr/bin/env python3
"""Análisis de robustez temporal sobre cache/robustez_trades.json (generado por audit_temporal.py).

Tareas: anual, regímenes de vol, crisis, correlación entre estrategias, degradación post-2015.
Imprime tablas y escribe robustez_temporal.md."""
import json, os, sys, math
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
TR = json.load(open(os.path.join(BASE, "cache", "robustez_trades.json")))

YEARS = list(range(2000, 2027))


def year_of(t):
    return int(t['sig_date'][:4])


def eq(trades):
    e = 1.0
    for t in trades:
        e *= (1 + t['net']/100)
    return (e-1)*100


def wr(trades):
    if not trades:
        return None
    return 100.0*sum(1 for t in trades if t['gross'] > 0)/len(trades)


def avg_net(trades):
    if not trades:
        return None
    return sum(t['net'] for t in trades)/len(trades)


def per_symbol_geo(trades, key=lambda t: year_of(t)):
    """P&L del año = media geométrica de las curvas por símbolo (convención leaderboard)."""
    by_sym = defaultdict(list)
    for t in trades:
        by_sym[(key(t), t['sym'])].append(t)
    keys = sorted(set(k[0] for k in by_sym))
    out = {}
    for k in keys:
        syms = [s for (kk, s) in by_sym if kk == k]
        prod = 1.0
        cnt = 0
        for s in set(syms):
            prod *= (1 + eq(by_sym[(k, s)])/100)
            cnt += 1
        out[k] = ((prod ** (1/cnt)) - 1)*100 if cnt else None
    return out


def fmt_row(name, cells, keys):
    return f"| {name} | " + " | ".join(cells) + " |"


# ================================================================ 1. RECORRIDO ANUAL
print("="*100)
print("1. P&L NETO POR AÑO (media geo símbolos; % sobre capital desplegado en el año)")
print("="*100)

annual = {}
for name, trades in TR.items():
    annual[name] = per_symbol_geo(trades)

hdr = "| estrategia | " + " | ".join(str(y)[2:] for y in YEARS) + " | total |"
lines = [hdr, "|" + "---|"*(len(YEARS)+3)]
for name, a in annual.items():
    cells = []
    for y in YEARS:
        v = a.get(y)
        cells.append(f"{v:+.1f}" if v is not None else "·")
    tot = eq(TR[name])  # note: total full-sample geo ya impreso en sanity; recomputar geo correcto
    by_sym = defaultdict(list)
    for t in TR[name]:
        by_sym[t['sym']].append(t)
    prod = 1.0
    for s, trs in by_sym.items():
        prod *= (1+eq(trs)/100)
    tot = (prod**(1/len(by_sym))-1)*100
    lines.append(f"| {name} | " + " | ".join(cells) + f" | {tot:+.0f} |")
md_annual = "\n".join(lines)
print(md_annual)

# concentración temporal: top-3 años como share del P&L total (en términos de log-retornos acumulados por símbolo es más fino; usar suma de log)
print("\n--- CONCENTRACIÓN TEMPORAL (share de los 3 mejores años sobre el P&L acumulado en log) ---")
conc = {}
for name, trades in TR.items():
    logs = defaultdict(float)   # año -> suma log(1+net) promediada entre símbolos presentes ese año
    per_year_logs = defaultdict(list)
    for t in trades:
        per_year_logs[(year_of(t), t['sym'])].append(math.log(1+t['net']/100))
    year_log = {}
    for y in YEARS:
        syms = [math.fsum(v) for (yy, s), v in per_year_logs.items() if yy == y]
        if syms:
            year_log[y] = sum(syms)/len(syms)
    total = sum(year_log.values())
    top3 = sorted(year_log.items(), key=lambda kv: -kv[1])[:3]
    pos_years = [kv for kv in year_log.items() if kv[1] > 0]
    share_top3 = (sum(v for _, v in top3)/total*100) if total > 0 else float('nan')
    conc[name] = dict(total_log=total, top3=top3, share_top3=share_top3,
                      n_pos=len(pos_years), n_neg=len([kv for kv in year_log.items() if kv[1] <= 0]))
    t3s = ", ".join(f"{y}:{v*100:+.1f}" for y, v in top3)
    print(f"{name:36s} totalΣlog={total*100:+7.1f}%p  top3=({t3s}) share_top3={share_top3:5.1f}%  años+:{conc[name]['n_pos']} años-:{conc[name]['n_neg']}")

# 2000-2015 vs 2016-2026
print("\n--- SUBPERIODOS 2000-2015 vs 2016-2026 (P&L geo del subperíodo, wr y net/trade) ---")
sub = {}
for name, trades in TR.items():
    row = {}
    for tag, ys in (("2000-15", range(2000, 2016)), ("2016-26", range(2016, 2027))):
        trs = [t for t in trades if year_of(t) in ys]
        by_sym = defaultdict(list)
        for t in trs:
            by_sym[t['sym']].append(t)
        prod = 1.0
        for s, v in by_sym.items():
            prod *= (1+eq(v)/100)
        geo = (prod**(1/len(by_sym))-1)*100 if by_sym else None
        row[tag] = dict(n=len(trs), wr=wr(trs), avg=avg_net(trs), geo=geo, nsym=len(by_sym))
    sub[name] = row
    a, b = row['2000-15'], row['2016-26']
    print(f"{name:36s} 15a: n={a['n']:4d} wr={a['wr'] or 0:5.1f}% avg={a['avg'] if a['avg'] is None else round(a['avg'],3):>6}% geo={'' if a['geo'] is None else f'{a[chr(103)+chr(101)+chr(111)]:+.0f}'} | 10a: n={b['n']:4d} wr={b['wr'] or 0:5.1f}% avg={'' if b['avg'] is None else round(b['avg'],3):>6}% geo={'' if b['geo'] is None else f'{b[chr(103)+chr(101)+chr(111)]:+.0f}'}")

# ================================================================ 2. REGIMEN VOL
print("\n" + "="*100)
print("2. RÉGIMEN DE VOLATILIDAD (vol realizada 20d anualizada del ETF en la fecha de señal; stress >20%)")
print("="*100)
reg = {}
for name, trades in TR.items():
    lo = [t for t in trades if not t['stress']]
    hi = [t for t in trades if t['stress']]
    reg[name] = dict(lo=lo, hi=hi)
    print(f"{name:36s} NORMAL n={len(lo):4d} wr={wr(lo) or 0:5.1f}% avg_net={avg_net(lo) or 0:+.3f}% geo={eq(lo):+8.1f}% || "
          f"STRESS n={len(hi):4d} wr={wr(hi) or 0:5.1f}% avg_net={avg_net(hi) or 0:+.3f}% geo={eq(hi):+8.1f}%")

# peor trade y cola en stress
print("\n--- COLA IZQUIERDA EN STRESS (peor trade, % trades < -5%, suma de pérdidas del 5% peor) ---")
for name, trades in TR.items():
    hi = reg[name]['hi']
    if not hi:
        continue
    srt = sorted(hi, key=lambda t: t['net'])
    tail = sum(t['net'] for t in srt[:max(1, len(srt)//20)])
    n5 = sum(1 for t in hi if t['net'] < -5)
    print(f"{name:36s} peor={srt[0]['net']:+.1f}%  n(<-5%)={n5}/{len(hi)}  cola5%Σ={tail:+.1f}%p")

# ================================================================ 3. CRISIS
print("\n" + "="*100)
print("3. CRISIS (trades con señal dentro de la ventana)")
CR_WINDOWS = {"2008-09": range(2008, 2010), "feb-mar 2020": {2020}, "2022": {2022}}
print("="*100)
for wname, ys in CR_WINDOWS.items():
    print(f"\n### {wname}")
    if wname == "feb-mar 2020":
        def inwin(t):
            return t['sig_date'][:7] in ('2020-02', '2020-03')
    else:
        def inwin(t, ys=ys):
            return year_of(t) in ys
    for name, trades in TR.items():
        trs = [t for t in trades if inwin(t)]
        if not trs:
            print(f"{name:36s} sin trades")
            continue
        by_sym = defaultdict(list)
        for t in trs:
            by_sym[t['sym']].append(t)
        prod = 1.0
        for s, v in by_sym.items():
            prod *= (1+eq(v)/100)
        geo = (prod**(1/len(by_sym))-1)*100
        print(f"{name:36s} n={len(trs):4d} wr={wr(trs):5.1f}% avg_net={avg_net(trs):+.3f}% geo_año={geo:+7.1f}% syms={sorted(by_sym)}")

# exposición en bear 2008-09 y 2022: ¿compras sistemáticas dentro del bajista?
print("\n--- COMPRAS DENTRO DE BEARS (señal con precio bajo SMA200 = contra-tendencia) ---")
for name, trades in TR.items():
    for wname, ys in (("2008-09", range(2008, 2010)), ("2022", {2022})):
        trs = [t for t in trades if year_of(t) in ys]
        below = [t for t in trs if t.get('below_sma200')]
    # se calcula aparte con marca below_sma200 enriquecida abajo

# ================================================================ 4. CORRELACIÓN TOP-5
print("\n" + "="*100)
print("4. CORRELACIÓN ENTRE ESTRATEGIAS")


def pearson(x, y):
    n = len(x)
    mx, my = sum(x)/n, sum(y)/n
    sxy = sum((a-mx)*(b-my) for a, b in zip(x, y))
    sx = math.sqrt(sum((a-mx)**2 for a in x)); sy = math.sqrt(sum((b-my)**2 for b in y))
    return sxy/(sx*sy) if sx and sy else float('nan')


TOP = ["willr5_qqq (lowest_close5)", "cutler_rsi3_qqq", "rsi2_below_10 (SPY)",
       "dip_2down_above200 (SPY)", "ibs_qqq_trend_hold3"]

# --- 4a) correlación DÍA A DÍA del P&L mark-to-market por estrategia (aproximación diaria pedida) ---
def daily_series(name):
    """dict date -> ret diario simple (%) de la pata de capital completa (cash entre trades)."""
    from engine import load_universe as _lu
    data = _lu()
    idxof = {s: {r['date']: k for k, r in enumerate(rows)} for s, rows in data.items()}
    used_syms = sorted(set(t['sym'] for t in TR[name]))
    daily = defaultdict(dict)  # sym -> date -> ret diario (fracción)
    for sym in used_syms:
        rows = data[sym]
        trs = sorted([t for t in TR[name] if t['sym'] == sym], key=lambda t: t['entry'])
        d = {}
        for t in trs:
            i0 = idxof[sym][t['entry']]; i1 = idxof[sym][t['exit']]
            comp = 1.0
            for k in range(i0, i1+1):
                a = rows[i0]['o'] if k == i0 else rows[k-1]['c']
                b = rows[i1]['o'] if k == i1 else rows[k]['c']
                d[rows[k]['date']] = b/a - 1
        daily[sym] = d
    # promedio entre símbolos (estrategia all4 = cartera eq peso por símbolo)
    alldates = sorted(set().union(*[set(d) for d in daily.values()]))
    out = {}
    for dt in alldates:
        vals = [daily[s].get(dt, 0.0) for s in used_syms]
        out[dt] = sum(vals)/len(used_syms)*100
    return out


print("\n--- 4a) CORRELACIÓN DE RETORNOS DIARIOS (mark-to-market, cash entre trades; % diarios) ---")
ds = {n: daily_series(n) for n in TOP}
alldates = sorted(set().union(*[set(v) for v in ds.values()]))
import itertools as _it
print("            " + "".join(f"{n[:16]:>18s}" for n in TOP))
corr_daily = {}
for a, b in _it.product(TOP, repeat=2):
    common = [dt for dt in alldates if (ds[a].get(dt, 0) != 0 or ds[b].get(dt, 0) != 0)]
    xs = [ds[a].get(dt, 0.0) for dt in common]; ys = [ds[b].get(dt, 0.0) for dt in common]
    corr_daily[(a, b)] = pearson(xs, ys)
for a in TOP:
    print(f"{a[:12]:12s}" + "".join(f"{corr_daily[(a,b)]:>18.2f}" for b in TOP))

# --- 4b) correlación anual geo (visión lenta) ---
def yearly_rets(name):
    return per_symbol_geo(TR[name])


yr = {n: yearly_rets(n) for n in TOP}
print("\n--- 4b) CORRELACIÓN DE RETORNOS ANUALES geo (2001-2026) ---")
print("            " + "".join(f"{n[:16]:>18s}" for n in TOP))
for a in TOP:
    row = []
    for b in TOP:
        common = [y for y in YEARS if yr[a].get(y) is not None and yr[b].get(y) is not None]
        xs = [yr[a][y] for y in common]; ys2 = [yr[b][y] for y in common]
        row.append(pearson(xs, ys2))
    print(f"{a[:12]:12s}" + "".join(f"{v:>18.2f}" for v in row))

# --- 4c) solapamiento de señales: misma semana (±3 días hábiles) y mismo símbolo ---
print("\n--- OVERLAP DE SEÑALES (mismo símbolo, señal a ≤3 días de distancia) ---")


def sigdates(name):
    return sorted(set((t['sym'], t['sig_date']) for t in TR[name]))


def overlap(a_set, b_set, days=4):
    from datetime import date as _d
    def parse(s):
        y, m, dd = map(int, s.split('-'))
        return _d(y, m, dd).toordinal()
    bysym = defaultdict(list)
    for s, dt in b_set:
        bysym[s].append(parse(dt))
    cnt = 0
    for s, dt in a_set:
        o = parse(dt)
        if any(abs(o-x) <= days for x in bysym[s]):
            cnt += 1
    return cnt


for a, b in _it.combinations(TOP, 2):
    A = sigdates(a); B = sigdates(b)
    ab = overlap(A, B); ba = overlap(B, A)
    print(f"{a[:26]:28s} vs {b[:26]:28s} A∩B={ab:4d}/{len(A):4d} ({100*ab/len(A):4.1f}%)  B∩A={ba:4d}/{len(B):4d} ({100*ba/len(B):4.1f}%)")

# --- 4d) drawdowns simultáneos: años donde las top-5 pierden juntas
print("\n--- AÑOS DE PÉRDIDA SIMULTÁNEA (todas las top-5 con geo<0 en el mismo año) ---")
for y in YEARS[1:]:
    vals = [yr[n].get(y) for n in TOP]
    if all(v is not None and v < 0 for v in vals):
        print(f"{y}: " + ", ".join(f"{n[:20]}={v:+.1f}" for n, v in zip(TOP, vals)))
neg3 = [(y, sum(1 for v in (yr[n].get(y) for n in TOP) if v is not None and v < 0)) for y in YEARS[1:]]
print("años con ≥3 de 5 en pérdida:", [f"{y}:{c}" for y, c in neg3 if c >= 3])

# ================================================================ 6. BEAR ENTRIES (below SMA200)
print("\n" + "="*100)
print("6. SEÑALES CONTRA-TENDENCIA (precio bajo SMA200 en la fecha de señal)")
for name, trades in TR.items():
    for wname, ys in (("2008-09", range(2008, 2010)), ("2020 feb-mar", None), ("2022", {2022})):
        if wname.startswith("2020"):
            trs = [t for t in trades if t['sig_date'][:7] in ('2020-02', '2020-03')]
        else:
            trs = [t for t in trades if year_of(t) in ys]
        below = [t for t in trs if t.get('below_sma200')]
        if not trs:
            continue
        print(f"{name:36s} {wname:14s} n={len(trs):4d} bajo_SMA200={len(below):4d} "
              f"({100*len(below)/len(trs):5.1f}%) P&L_below={eq(below):+7.1f}% wr_below={(wr(below) or 0):5.1f}%")

# ================================================================ 5. DEGRADACIÓN POST-2015
print("\n" + "="*100)
print("5. EDGE POR TRADE POR DÉCADA (media net/trade %, wr%)")
print("="*100)
for name, trades in TR.items():
    cells = []
    for d in ((2000, 2009), (2010, 2019), (2020, 2026)):
        trs = [t for t in trades if d[0] <= year_of(t) <= d[1]]
        cells.append(f"{d[0]}s n={len(trs):4d} wr={wr(trs) or 0:5.1f}% avg={avg_net(trs)}")
    out = []
    for dd in ((2000, 2009), (2010, 2019), (2020, 2026)):
        trs = [t for t in trades if dd[0] <= year_of(t) <= dd[1]]
        a = avg_net(trs)
        out.append(f"{dd[0]}-{dd[1]}: n={len(trs):4d} wr={(wr(trs) or 0):5.1f}% net/trade={a:+.3f}%" if trs else f"{dd[0]}-{dd[1]}: sin trades")
    print(f"{name:36s} " + " | ".join(out))
