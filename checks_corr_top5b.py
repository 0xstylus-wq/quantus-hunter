#!/usr/bin/env python3
"""Complemento cuantitativo del analisis de dependencia top-5 (loteD):
  F) Numero efectivo de apuestas independientes (participation ratio sobre autovalores de la matriz rho).
  G) Portfolio eq-peso de las 5: curva, DD max, y comportamiento feb-mar 2020 vs miembros.
  H) Solapamiento a nivel de SENAL (mismo simbolo, entradas a <=3 dias habiles) por par.
  I) Evidencia de fragilidad al slippage desde costs_results.json para las 5.
Escribe cache/corr_top5_results.json con la matriz final.
"""
import json, os, sys, math, itertools
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe
from analyze_corr_top5 import (daily_mtm, pearson, collect_trades, NAMES, KEY_BUNDLE, agg_from_trades)

BASE = os.path.dirname(os.path.abspath(__file__))


def main():
    data = load_universe()
    trades = collect_trades(data)
    keys = ('cutler', 'willr5', 'golden', 'bb2', 'dip2')
    ds = {k: daily_mtm(trades[k], data) for k in keys}
    alldates = sorted(set().union(*[set(v) for v in ds.values()]))

    # ---- matriz full sample (convencion §4a viejo)
    corr, n_common = {}, {}
    for a, b in itertools.combinations(keys, 2):
        common = [dt for dt in alldates if (ds[a].get(dt, 0) != 0 or ds[b].get(dt, 0) != 0)]
        corr[(a, b)] = pearson([ds[a].get(dt, 0.0) for dt in common], [ds[b].get(dt, 0.0) for dt in common])
        n_common[(a, b)] = len(common)

    # ---- F) numero efectivo de apuestas: participation ratio (sum lambda)^2 / sum lambda^2 sobre autovalores
    def eff_rank(mat_keys):
        # matriz simetrica 5x5 con 1 en diagonal
        M = [[0.0] * 5 for _ in range(5)]
        for i, a in enumerate(keys):
            M[i][i] = 1.0
            for j, b in enumerate(keys):
                if i == j: continue
                M[i][j] = corr[(a, b)] if (a, b) in corr else corr[(b, a)]
        # autovalores por iteracion de potencias / QR simple: usar numpy si existe, sino Jacobi
        try:
            import numpy as np
            ev = np.linalg.eigvalsh(np.array(M))
        except ImportError:
            ev = jacobi_eigvals(M)
        ev = [max(e, 0.0) for e in ev]
        s1, s2 = sum(ev), sum(e * e for e in ev)
        return (s1 * s1) / s2 if s2 else float('nan'), sorted(ev, reverse=True)

    def jacobi_eigvals(M):
        # rotaciones de Jacobi para matrices simetricas pequenas
        import copy
        A = copy.deepcopy(M); n = len(A)
        for _ in range(100):
            p, q = 0, 1
            offmax = 0.0
            for i in range(n):
                for j in range(i + 1, n):
                    if abs(A[i][j]) > offmax:
                        offmax, p, q = abs(A[i][j]), i, j
            if offmax < 1e-12: break
            theta = (A[q][q] - A[p][p]) / (2 * A[p][q])
            t = math.copysign(1.0, theta) / (abs(theta) + math.sqrt(1 + theta * theta)) if theta != 0 else 1.0
            c = 1 / math.sqrt(1 + t * t); s = t * c
            for k in range(n):
                akp, akq = A[k][p], A[k][q]
                A[k][p] = c * akp - s * akq
                A[k][q] = s * akp + c * akq
            for k in range(n):
                apk, aqk = A[p][k], A[q][k]
                A[p][k] = c * apk - s * aqk
                A[q][k] = s * apk + c * aqk
        return [A[i][i] for i in range(n)]

    pr, ev = eff_rank(keys)
    print("F) Numero EFECTIVO de apuestas independientes (participation ratio de la matriz rho):")
    print(f"   autovalores: {[round(e,2) for e in ev]}")
    print(f"   N efectivo = {pr:.2f} sobre 5 estrategias nominale -> "
          f"{100*pr/5:.0f}% de la diversificacion nominal")

    # ---- G) portfolio eq-peso diario
    port = {}
    for dt in alldates:
        port[dt] = sum(ds[k].get(dt, 0.0) for k in keys) / len(keys)
    dates_sorted = sorted(port)
    eq = 1.0; peak = 1.0; dd = 0.0; dd_date = None
    curve = []
    for dt in dates_sorted:
        eq *= (1 + port[dt] / 100)
        curve.append((dt, eq))
        if eq > peak: peak = eq
        d = (peak - eq) / peak * 100
        if d > dd: dd, dd_date = d, dt
    print("\nG) PORTFOLIO EQ-PESO DIARIO de las 5 (retornos mtm promedio, cash entre trades):")
    print(f"   retorno compuesto neto-mtm: {(eq-1)*100:+.1f}% | DD max {dd:.1f}% ({dd_date}) | dias={len(dates_sorted)}")
    # dd de cada miembro en la misma convencion (curva mtm compuesta)
    print("   DD max de cada estrategia sobre su curva mtm diaria (misma convencion):")
    for k in keys:
        e2 = 1.0; pk = 1.0; d2 = 0.0
        for dt in dates_sorted:
            e2 *= (1 + ds[k].get(dt, 0.0) / 100)
            pk = max(pk, e2); d2 = max(d2, (pk - e2) / pk * 100)
        print(f"     {NAMES[k][:46]:48s} curva={(e2-1)*100:+9.1f}% dd={d2:5.1f}%")
    # feb-mar 2020 del portfolio
    p20 = [port[dt] for dt in dates_sorted if '2020-02' <= dt[:7] <= '2020-03']
    e20 = math.prod(1 + x / 100 for x in p20)
    print(f"   portfolio feb-mar 2020: geo {100*(e20-1):+.1f}% (n={len(p20)} dias)")

    # ---- H) solapamiento de senales (mismo simbolo, <=3 dias habiles entre entradas)
    print("\nH) Solapamiento de SENAL por par (mismo simbolo; entrada A dentro de +-3 dias habiles de alguna entrada B):")
    from datetime import date as _d

    def parse(s):
        y, m, dd_ = map(int, s.split('-'))
        return _d(y, m, dd_).toordinal()

    entries = {}
    for k in keys:
        bysym = defaultdict(list)
        for sym, ts in trades[k].items():
            for t in ts:
                bysym[sym].append(parse(t['entry']))
        for sym in bysym: bysym[sym].sort()
        entries[k] = bysym

    def overlap_pct(a, b, days=3):
        import bisect
        A = entries[a]; B = entries[b]
        tot = hit = 0
        for sym in set(A) & set(B):
            bl = B[sym]
            for x in A[sym]:
                tot += 1
                i = bisect.bisect_left(bl, x - days)
                j = bisect.bisect_right(bl, x + days)
                if j > i:
                    hit += 1
        return hit, tot

    for a, b in itertools.combinations(keys, 2):
        h, t = overlap_pct(a, b)
        shared = sorted(set(entries[a]) & set(entries[b]))
        print(f"   {NAMES[a][:30]:32s} vs {NAMES[b][:30]:32s} senales de A solapadas: {h}/{t} "
              f"({100*h/max(t,1):4.1f}%) syms={shared}")

    # ---- I) fragilidad al slippage (costs_results.json)
    print("\nI) costs_results.json (evidencia slip_fragil de las 5):")
    cr = json.load(open(os.path.join(BASE, 'cache', 'costs_results.json')))
    fin = {f['key']: f for f in cr.get('finalists', [])}
    for k in keys:
        row = fin.get(KEY_BUNDLE[k])
        if row is None:
            print(f"   {NAMES[k][:46]:48s} sin fila en costs_results.json")
        else:
            print(f"   {NAMES[k][:46]:48s} " + json.dumps({kk: vv for kk, vv in row.items() if kk != 'key'}))

    # ---- persistir resultados
    out = dict(
        corr_full={f"{a}|{b}": round(corr[(a, b)], 4) for (a, b) in corr},
        n_common_days={f"{a}|{b}": n_common[(a, b)] for (a, b) in n_common},
        effective_n_bets=round(pr, 2), eigenvalues=[round(e, 3) for e in ev],
        portfolio=dict(compound_net_pct=round((eq - 1) * 100, 1), max_dd_pct=round(dd, 1), dd_date=dd_date,
                       feb_mar_2020_geo_pct=round(100 * (e20 - 1), 1)),
    )
    p = os.path.join(BASE, 'cache', 'corr_top5_results.json')
    json.dump(out, open(p + '.tmp', 'w'), indent=1)
    os.replace(p + '.tmp', p)
    print(f"\nescrito {p}")


if __name__ == '__main__':
    main()
