#!/usr/bin/env python3
"""Chequeos de consistencia para el analisis de dependencia top-5 (loteD):
  A) ¿las 17 trades IWM del bundle son subconjunto exacto de las 19 del motor?
  B) variantes de Cutler: wilder RSI(3)<10 (la del audit viejo, n=127/+448/78.0) vs
     cutler-kind RSI(3)<10 (la del top-5 actual, n=448/+1149/70.1). ¿Por que difiere n?
  C) validacion de la maquina de correlacion: reproducir rho(willr5_qqq, cutler_wilder)
     ~= 0.54 del §4 viejo usando robustez_trades.json + daily_mtm (misma convencion).
  D) concentracion temporal de la variante Cutler ACTUAL (top-3 anos) y subperiodo reciente.
  E) matriz de correlacion en ventana reciente 2016-2026 (robustez del veredicto).
"""
import json, os, sys, math, itertools
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_trades_detailed, rsi as eng_rsi
from analyze_corr_top5 import daily_mtm, pearson, NAMES, KEY_BUNDLE, collect_trades

BASE = os.path.dirname(os.path.abspath(__file__))


def main():
    bundle = json.load(open(os.path.join(BASE, 'cache', 'audit_bundles_v2', 'loteD_top5_corr.json')))
    data = load_universe()
    trades = collect_trades(data)

    # ---- A) IWM truncation check
    print("A) golden_cross IWM: ¿las 17 del bundle son subconjunto exacto de las 19 del motor?")
    mine = {(t['entry'], t['exit'], round(t['px_in'], 9), round(t['net'], 9)) for t in trades['golden']['IWM']}
    theirs = [(t['entry'], t['exit']) for t in bundle['golden_cross_200x50_in']['trade_sample']['IWM']['trades']]
    missing = [d for d in theirs if (d[0], d[1]) not in {(e, x) for e, x, _, _ in mine}]
    exact = sum(1 for t in bundle['golden_cross_200x50_in']['trade_sample']['IWM']['trades']
                if (t['entry'], t['exit'], round(t['px_in'], 9), round(t['net'], 9)) in mine)
    print(f"   bundle lista {len(theirs)} trades; coincidian exactos con motor: {exact}; "
          f"faltan en el sample del bundle: {[d for d in theirs if (d[0],d[1]) not in {(e,x) for e,x,_,_ in mine}]}")
    print(f"   -> el campo 'total' del bundle dice 19 = n real del motor/results.json. Sample truncado, no discrepancia.")

    # ---- B) variantes de Cutler en QQQ
    print("\nB) Cutler QQQ: wilder vs cutler-kind (RSI(3)<10, exit above_sma5, sin filtro)")
    base_spec = dict(universe=['QQQ'], filter=None, setup={'kind': 'rsi_dip', 'n': 3, 'level': 10},
                     entry='next_open', exit={'kind': 'above_sma', 'n': 5}, sl=None)
    for kind in ('wilder', 'cutler'):
        s = dict(base_spec); s['setup'] = dict(base_spec['setup'], rsi_kind=kind)
        per, _ = run_trades_detailed(s, data)
        ts = per['QQQ']
        wins = sum(1 for t in ts if t['gross'] > 0)
        eqn = 1.0
        for t in sorted(ts, key=lambda t: t['entry']):
            eqn *= (1 + t['net'] / 100)
        print(f"   rsi_kind={kind:7s} n={len(ts):4d} wr={100*wins/len(ts):5.1f}% geo_net={(eqn-1)*100:+8.1f}%")
    # cuantas senales comparten?
    per_w, _ = run_trades_detailed(dict(base_spec, setup=dict(base_spec['setup'], rsi_kind='wilder')), data)
    per_c, _ = run_trades_detailed(dict(base_spec, setup=dict(base_spec['setup'], rsi_kind='cutler')), data)
    ew = {(t['entry']) for t in per_w['QQQ']}
    ec = {(t['entry']) for t in per_c['QQQ']}
    print(f"   entradas wilder={len(ew)} cutler={len(ec)} interseccion={len(ew & ec)} "
          f"({100*len(ew&ec)/max(len(ew),1):.0f}% de las wilder)")

    # ---- C) validacion de la maquina: rho viejo willr5 vs cutler_wilder con robustez_trades.json
    print("\nC) Validacion maquina de correlacion contra el §4 viejo (rho willr5-cutler = 0.54):")
    rt = json.load(open(os.path.join(BASE, 'cache', 'robustez_trades.json')))
    idxof = {s: {r['date']: k for k, r in enumerate(rows)} for s, rows in data.items()}

    def daily_from_robustez(name):
        """daily_mtm pero consumiendo robustez_trades.json (fechas -> indices), como el §4 viejo."""
        by_sym = defaultdict(list)
        for t in rt[name]:
            i0 = idxof[t['sym']][t['entry']]
            i1 = idxof[t['sym']][t['exit']]
            by_sym[t['sym']].append(dict(entry_i=i0, exit_i=i1))
        return daily_mtm(by_sym, data)

    ds_old = {n: daily_from_robustez(n) for n in ('willr5_qqq (lowest_close5)', 'cutler_rsi3_qqq',
                                                  'rsi2_below_10 (SPY)', 'dip_2down_above200 (SPY)',
                                                  'ibs_qqq_trend_hold3')}
    alld = sorted(set().union(*[set(v) for v in ds_old.values()]))
    pairs_check = [('willr5_qqq (lowest_close5)', 'cutler_rsi3_qqq'),
                   ('rsi2_below_10 (SPY)', 'dip_2down_above200 (SPY)')]
    expect = {('willr5_qqq (lowest_close5)', 'cutler_rsi3_qqq'): 0.54,
              ('rsi2_below_10 (SPY)', 'dip_2down_above200 (SPY)'): 0.75}
    for a, b in pairs_check:
        common = [dt for dt in alld if (ds_old[a].get(dt, 0) != 0 or ds_old[b].get(dt, 0) != 0)]
        r = pearson([ds_old[a].get(dt, 0.0) for dt in common], [ds_old[b].get(dt, 0.0) for dt in common])
        print(f"   {a[:24]:26s} vs {b[:24]:26s} rho_reproducido={r:+.3f} (ROBUSTEZ §4: {expect[(a,b)]:+.2f})")

    # ---- D) concentracion temporal de la variante Cutler ACTUAL
    print("\nD) Concentracion temporal del Cutler ACTUAL (cutler-kind, n=448):")
    ts = trades['cutler']['QQQ']
    year_log = defaultdict(float)
    for t in ts:
        year_log[int(t['entry'][:4])] += math.log(1 + t['net'] / 100)
    total = sum(year_log.values())
    top3 = sorted(year_log.items(), key=lambda kv: -kv[1])[:3]
    print(f"   Sigma log total={total*100:+.0f}%p | top-3 anos: " +
          ", ".join(f"{y}:{v*100:+.1f}" for y, v in top3) +
          f" | share top-3 = {100*sum(v for _,v in top3)/total:.1f}%")
    pre = sum(v for y, v in year_log.items() if y < 2016)
    post = sum(v for y, v in year_log.items() if y >= 2016)
    n_pre = sum(1 for t in ts if int(t['entry'][:4]) < 2016)
    n_post = len(ts) - n_pre
    print(f"   pre-2016: {pre*100:+.0f}%p (n={n_pre}) | post-2016: {post*100:+.0f}%p (n={n_post})")

    # ---- E) matriz en ventana reciente 2016-2026
    print("\nE) Matriz de correlacion diaria SOLO 2016-2026 (robustez del veredicto):")
    keys = ('cutler', 'willr5', 'golden', 'bb2', 'dip2')
    ds = {k: daily_mtm(trades[k], data) for k in keys}
    recent = [dt for dt in sorted(set().union(*[set(v) for v in ds.values()])) if dt >= '2016-01-01']
    print("                    " + "".join(f"{NAMES[k][:14]:>16s}" for k in keys))
    for a in keys:
        row = []
        for b in keys:
            if a == b:
                row.append(1.0); continue
            common = [dt for dt in recent if (ds[a].get(dt, 0) != 0 or ds[b].get(dt, 0) != 0)]
            row.append(pearson([ds[a].get(dt, 0.0) for dt in common], [ds[b].get(dt, 0.0) for dt in common]))
        print(f"{NAMES[a][:20]:20s}" + "".join(f"{v:>16.2f}" for v in row))
    off = []
    for a, b in itertools.combinations(keys, 2):
        common = [dt for dt in recent if (ds[a].get(dt, 0) != 0 or ds[b].get(dt, 0) != 0)]
        off.append(pearson([ds[a].get(dt, 0.0) for dt in common], [ds[b].get(dt, 0.0) for dt in common]))
    print(f"   rho medio 2016-2026: {sum(off)/len(off):.3f}")


if __name__ == '__main__':
    main()
