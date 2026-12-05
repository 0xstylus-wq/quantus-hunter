#!/usr/bin/env python3
"""Auditoría de ROBUSTEZ TEMPORAL y por régimen (subagente risk).

Reimplementa las reglas EXACTAS del motor (engine.run_strategy / bb_extra2.run_bb_kind)
pero exponiendo cada trade con fecha, precio de entrada/salida y P&L neto, para poder:
  1) P&L neto POR AÑO calendario (atribución por año de la señal/entrada).
  2) Régimen de volatilidad realizada 20d del propio ETF (>20% anual = stress).
  3) Crisis específicas: 2008-09, feb-mar 2020, 2022 completo.
  4) Correlación entre estrategias top (retornos por trade alineados por año-señal común).
  5) Degradación post-2015 del edge por trade (RSI2 Connors y demás).

Convenciones replicadas de engine.py:
  - señal en cierre i -> entrada open i+1; salida apertura tras cruce SMA con sma[j-1]
  - SL contra LOW inclusive desde la vela de entrada; SL gana a TP en misma vela
  - comisión default 5 bps por lado (engine) / 10 bps (bb_extra2 IBS)
  - una posición a la vez por símbolo, re-entrada al día siguiente de salir

Salida: cache/robustez_trades.json (todos los trades) + robustez_temporal.md.
"""
import json, os, sys, math
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, sma, rsi  # indicadores idénticos al motor

BASE = os.path.dirname(os.path.abspath(__file__))
OUT_JSON = os.path.join(BASE, "cache", "robustez_trades.json")
OUT_MD = os.path.join(BASE, "robustez_temporal.md")


# ------------------------------------------------------------------ setup/exit: réplica exacta de engine.setup_ok_at ----
def setup_ok(rows, closes, rsi_series, spec_setup, i):
    k = spec_setup['kind']
    if k == 'never':
        return False
    if k in ('lowest_close', 'highest_close'):
        nb = spec_setup.get('n', 5)
        if i < nb - 1:
            return False
        window = closes[i-nb+1:i+1]
        return closes[i] <= min(window) if k == 'lowest_close' else closes[i] >= max(window)
    if k == 'range_position':
        nb = spec_setup.get('n', 1)
        if i < nb - 1:
            return False
        hh = max(r['h'] for r in rows[i-nb+1:i+1])
        ll = min(r['l'] for r in rows[i-nb+1:i+1])
        if hh == ll:
            return False
        rp = (closes[i] - ll) / (hh - ll)
        if 'buy_below' in spec_setup:
            return rp < spec_setup['buy_below']
        return rp > spec_setup.get('sell_above', 0.85)
    if k == 'rsi_dip':
        r = rsi_series[i]
        return r is not None and r < spec_setup['level']
    if k == 'lower_closes':
        # FIX audit multiagente 2026-12-03 (igual que engine.py actual): definición estricta,
        # sin fallback `or _lc(...)`. k cierres consecutivos estrictamente decrecientes.
        m = spec_setup['k']
        if i < m:
            return False
        return all(closes[i-j] < closes[i-j-1] for j in range(m))
    if k == 'higher_closes':
        m = spec_setup['k']
        return all(closes[i-j] > closes[i-j-1] for j in range(m)) and i >= m and closes[i-m] < closes[i-m+1]
    if k == 'gap_down':
        return (rows[i]['o']/closes[i-1]-1)*100 <= -spec_setup['pct']
    raise ValueError(k)


def _lc(closes, i, m):
    return all(closes[i-j] < closes[i-j-1] for j in range(1, m))


def vol14(closes, i):
    if i < 14:
        return None
    return sum(abs(closes[k]/closes[k-1]-1.0) for k in range(i-13, i+1))/14.0


def atr(rows, i, n=14):
    if i < n:
        return None
    s = 0.0
    for k in range(i-n+1, i+1):
        r = rows[k]; pc = rows[k-1]['c']
        s += max(r['h']-r['l'], abs(r['h']-pc), abs(r['l']-pc))
    return s/n


# ------------------------------------------------------------------ run con trades expuestos ----
def run_trades_engine(strat, rows, commission=0.0005):
    """Copia de engine.run_strategy para un símbolo, devolviendo la lista de trades."""
    closes = [r['c'] for r in rows]
    n = len(rows)
    f = strat.get('filter')
    sma_f = sma(closes, f['n']) if f and f['kind'] == 'sma' else [None]*n
    need_rsi = strat['setup']['kind'] == 'rsi_dip'
    rsi_series = rsi(closes, strat['setup'].get('n', 14)) if need_rsi else [None]*n
    ex = strat['exit']
    exit_sma_n = ex['n'] if ex['kind'] in ('above_sma', 'below_sma') else None
    sma_x = sma(closes, exit_sma_n) if exit_sma_n else [None]*n

    setups = set()
    for i in range(30, n):
        if f and f['kind'] == 'sma' and (sma_f[i] is None or closes[i] <= sma_f[i]):
            continue
        if setup_ok(rows, closes, rsi_series, strat['setup'], i):
            setups.add(i)

    trades = []
    i = 0
    while i < n-1:
        if i in setups:
            s = i
            e = i if strat.get('entry') == 'same_close' else i+1
            if e >= n:
                break
            px_in = closes[s] if strat.get('entry') == 'same_close' else rows[e]['o']
            slv = strat.get('sl')
            if slv is None:
                sl = -1.0
            elif slv['mode'] == 'pct':
                sl = px_in*(1-slv['v']/100.0)
            elif slv['mode'] == 'vol14':
                v = vol14(closes, s)
                if v is None:
                    i += 1; continue
                sl = px_in*(1-slv['mult']*v)
            elif slv['mode'] == 'atr14':
                a = atr(rows, s)
                if a is None:
                    i += 1; continue
                sl = px_in*(1-slv['mult']*a/px_in)
            else:
                raise ValueError(slv['mode'])
            tp = ex.get('tp_pct')
            exit_px, exit_i, reason = None, None, None
            j = e
            while j < n:
                r = rows[j]
                if sl > 0 and r['l'] <= sl:
                    exit_px, exit_i, reason = sl, j, 'SL'; break
                if tp and r['h'] >= px_in*(1+tp/100.0):
                    exit_px, exit_i, reason = px_in*(1+tp/100.0), j, 'TP'; break
                if ex['kind'] == 'above_sma' and j > e and sma_x[j-1] is not None and closes[j-1] > sma_x[j-1]:
                    exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                if ex['kind'] == 'below_sma' and j > e and sma_x[j-1] is not None and closes[j-1] < sma_x[j-1]:
                    exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                if ex['kind'] == 'max_hold' and j >= e + ex.get('days', 999):
                    exit_px, exit_i, reason = closes[j], j, 'TIME'; break
                if ex['kind'] == 'tp_sl' and ex.get('max_hold_days') and j >= e + ex['max_hold_days']:
                    exit_px, exit_i, reason = closes[j], j, 'TIME'; break
                j += 1
            if exit_px is None:
                exit_px, exit_i, reason = rows[n-1]['c'], n-1, 'OPEN'
            gross = (exit_px/px_in - 1.0)*100
            net = ((exit_px*(1-commission))/(px_in/(1-commission)) - 1.0)*100
            lev = strat.get('leverage', 1)
            trades.append(dict(sig_date=rows[s]['date'], entry=rows[e]['date'],
                               exit=rows[exit_i]['date'], reason=reason,
                               gross=gross*lev if lev != 1 else gross,
                               net=net*lev if lev != 1 else net))
            i = exit_i + 1 if reason != 'OPEN' else n
        else:
            i += 1
    return trades


def run_trades_bb2(rows, buy_fn, exit_fn, commission=0.001):
    """Copia de bb_extra2.run_bb_kind con trades expuestos (comisión 10 bps como el runner)."""
    closes = [r['c'] for r in rows]
    trades = []
    i = 30
    while i < len(rows) - 1:
        if buy_fn(i):
            e = i + 1
            px_in = rows[e]['o']
            exit_px, exit_i = None, None
            j = e
            while j < len(rows):
                if j > e and exit_fn(j-1, closes):
                    exit_px, exit_i = rows[j]['o'], j; break
                j += 1
            if exit_px is None:
                exit_px, exit_i = rows[-1]['c'], len(rows)-1
            gross = (exit_px/px_in - 1)*100
            net = ((exit_px*(1-commission))/(px_in/(1-commission)) - 1)*100
            trades.append(dict(sig_date=rows[i]['date'], entry=rows[e]['date'],
                               exit=rows[exit_i]['date'], reason='EXIT', gross=gross, net=net))
            i = exit_i + 1
        else:
            i += 1
    return trades


# ------------------------------------------------------------------ IBS QQQ (motor bb2) ----
def run_ibs_qqq(rows):
    """IBS QQQ trend rp20 SMA200 hold3d: spec del dossier corre por ENGINE (max_hold=3), no bb2.
    engine: setup range_position n=1 buy_below 0.2, filter sma200, exit max_hold days=3."""
    return run_trades_engine(dict(
        universe=['QQQ'], filter={'kind': 'sma', 'n': 200},
        setup={'kind': 'range_position', 'n': 1, 'buy_below': 0.2},
        entry='next_open', exit={'kind': 'max_hold', 'days': 3}, sl=None), rows)


# ------------------------------------------------------------------ estrategias auditadas ----
ALL4 = ["SPY", "QQQ", "DIA", "IWM"]
STRATS = {
    "cutler_rsi3_qqq": dict(
        universe=["QQQ"], filter=None, setup={"kind": "rsi_dip", "n": 3, "level": 10},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "rsi2_below_10 (SPY)": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200}, setup={"kind": "rsi_dip", "n": 2, "level": 10},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "sma200_pullback_3down (all4)": dict(
        universe=ALL4, filter={"kind": "sma", "n": 200}, setup={"kind": "lower_closes", "k": 3},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "dip_3down_nofilter (SPY)": dict(
        universe=["SPY"], filter=None, setup={"kind": "lower_closes", "k": 3},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "willr5_qqq (lowest_close5)": dict(
        universe=["QQQ"], filter=None, setup={"kind": "lowest_close", "n": 5},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "ibs_qqq_trend_hold3": {"_ibs": True},
    "gapdown_1pct_above200_tp_sl (SPY)": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200}, setup={"kind": "gap_down", "pct": 1.0},
        entry="next_open", exit={"kind": "tp_sl", "tp_pct": 1.5, "max_hold_days": 3}, sl=None),
    "dip_2down_above200 (SPY)": dict(
        universe=["SPY"], filter={"kind": "sma", "n": 200}, setup={"kind": "lower_closes", "k": 2},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    # extras para contexto de régimen/stress (mismas familias del dossier)
    "rsi2_all4_sl3_tp6": dict(
        universe=ALL4, filter={"kind": "sma", "n": 200}, setup={"kind": "rsi_dip", "n": 2, "level": 15},
        entry="next_open", exit={"kind": "tp_sl", "tp_pct": 6.0, "max_hold_days": 30}, sl={"mode": "pct", "v": 3.0}),
    "willr5_all4 (lowest_close5)": dict(
        universe=ALL4, filter=None, setup={"kind": "lowest_close", "n": 5},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
}


def collect(data):
    out = {}
    for name, spec in STRATS.items():
        trades = []
        if spec.get('_ibs'):
            trades += [dict(t, sym='QQQ') for t in run_ibs_qqq(data['QQQ'])]
        else:
            for sym in spec['universe']:
                tr = run_trades_engine(spec, data[sym])
                trades += [dict(t, sym=sym) for t in tr]
        out[name] = trades
    # enriquecer: ¿la señal ocurre por debajo de la SMA200 del símbolo? (compra contra-tendencia)
    sma200s = {sym: sma([r['c'] for r in rows], 200) for sym, rows in data.items()}
    idx = {sym: {r['date']: k for k, r in enumerate(rows)} for sym, rows in data.items()}
    for name, trades in out.items():
        for t in trades:
            s = t['sym']; k = idx[s].get(t['sig_date'])
            v = sma200s[s][k] if k is not None else None
            c = data[s][k]['c'] if k is not None else None
            t['below_sma200'] = (v is not None and c <= v)
    return out


# ------------------------------------------------------------------ volatilidad realizada ----
def realized_vol20(rows):
    """vol anualizada sobre log-returns 20d en cada fecha."""
    vols = {}
    for i in range(1, len(rows)):
        pass
    # vectorizado simple
    import math as _m
    lr = [0.0] + [_m.log(rows[k]['c']/rows[k-1]['c']) for k in range(1, len(rows))]
    out = {}
    s = ss = 0.0
    dq = []
    for i in range(len(rows)):
        x = lr[i]
        dq.append(x); s += x; ss += x*x
        if len(dq) > 20:
            y = dq.pop(0); s -= y; ss -= y*y
        if len(dq) == 20:
            m = s/20.0
            var = max(ss/20.0 - m*m, 0.0)
            out[rows[i]['date']] = (var ** 0.5) * (252 ** 0.5) * 100
    return out


def main():
    data = load_universe()
    volreg = {sym: realized_vol20(rows) for sym, rows in data.items()}

    def sig_year(t):
        return int(t['sig_date'][:4])

    all_trades = collect(data)

    # enriquecer con régimen de vol (medido en la fecha de señal)
    for name, trades in all_trades.items():
        for t in trades:
            sym = t['sym']
            v = volreg[sym].get(t['sig_date'])
            t['vol20'] = v
            t['stress'] = (v is not None and v > 20.0)

    # -------- sanity check contra dossier agg --------
    print("== SANITY: total net geo por estrategia vs dossier ==")
    for name, trades in all_trades.items():
        by_sym = defaultdict(list)
        for t in trades:
            by_sym[t['sym']].append(t)
        prod = 1.0
        for sym, trs in by_sym.items():
            eqn = 1.0
            for t in trs:
                eqn *= (1 + t['net']/100)
            prod *= eqn
        geo = (prod ** (1/len(by_sym)) - 1)*100
        wr = sum(1 for t in trades if t['gross'] > 0)/len(trades)*100
        print(f"{name:36s} n={len(trades):5d} wr={wr:5.1f}% net_geo_full={geo:+8.1f}%")

    json.dump(all_trades, open(OUT_JSON+'.tmp', 'w'))
    os.replace(OUT_JSON+'.tmp', OUT_JSON)
    print(f"\nescrito {OUT_JSON}")


if __name__ == '__main__':
    main()
