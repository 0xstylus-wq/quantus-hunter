#!/usr/bin/env python3
"""Runner de estrategias SHORT (2026-12-04).

El engine.py es long-only por diseno (validado por 5 auditorias). Para analizar la performance
short SIN arriesgar una regresion en el motor long, este modulo implementa un loop short ESPEJO:
misma semantica de fills (gap-through pesimista, comision por lado, entrada en open siguiente)
pero vendiendo primero y comprando para cerrar.

Semantica del short (espejo exacto del long):
  - Setup detecta sobrecompra (RSI > level, higher_closes, highest_close).
  - Entrada: open de la vela siguiente (px_in = open[e]).
  - PnL del trade: (px_in - px_out)/px_in * 100  (ganas cuando el precio BAJA).
  - SL: si el precio SUBE por encima del stop (gap-through pesimista: fill en el open si salta).
  - TP: si el precio baja hasta el target.
  - Exits espejo: below_sma (precio cruza bajo la media), max_hold, death_cross invertido.

Comision y slippage: mismos parametros que engine.run_strategy (5 bps/lado default).

Uso standalone para probar; el mining short usa mine_run_short.py que llama a run_short_strategy.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import sma, rsi, vol14, atr, COMMISSION


def setup_short_ok_at(rows, closes, ind, spec, i):
    """Espejo short de engine.setup_ok_at: detecta sobrecompra / fuerza.
    FIX 2026-12-04: el generador short emite kind='rsi_dip'/'lowest_close' (reusa los kinds del
    engine con umbral invertido via el tag rsi_ob/highest_close). Aca se mapean al criterio short."""
    k = spec['kind']
    if k == 'higher_closes':
        # FIX auditor generador 2026-12-04: la condicion extra 'closes[i-m] > closes[i-m+1]'
        # contradecia la racha alcista estricta (set vacio, n=0 siempre). El engine long usa
        # solo la racha estricta para lower_closes; el espejo short es identico sin el extra.
        m = spec['k']
        return all(closes[i-j] > closes[i-j-1] for j in range(m)) and i >= m
    if k == 'rsi_dip':
        # en modo short el level se interpreta como UMBRAL SUPERIOR (RSI > level = sobrecompra).
        # El generador pone level in {70,75,80,90,95} para shorts; aqui comparamos al reves.
        r = ind['rsi'][i]
        return r is not None and r > spec['level']
    if k == 'lowest_close':
        # en modo short: cierre en el MAXIMO de los ultimos n (sobrecompra), no el minimo.
        nb = spec.get('n', 5)
        if i < nb - 1: return False
        window = closes[i-nb+1:i+1]
        return closes[i] >= max(window)
    raise ValueError(f"setup short kind {k}")


def run_short_strategy(strat, data, commission=COMMISSION):
    """Corre una estrategia SHORT por simbolo y agrega. Espejo semantico de engine.run_strategy."""
    per_sym = {}
    for sym in strat.get('universe', []):
        if sym not in data: continue
        rows = data[sym]
        closes = [r['c'] for r in rows]
        n = len(rows)
        f = strat.get('filter')
        ind = {}
        # filtro short espejo: close < SMA(n) (debajo de la media = regimen bajista) o sin filtro
        ind['sma_f'] = sma(closes, f['n']) if f and f['kind'] == 'sma' else [None]*n
        need_rsi = strat['setup']['kind'] in ('rsi_ob', 'rsi_dip')   # FIX: el generador short usa kind rsi_dip con level invertido
        ind['rsi'] = rsi(closes, strat['setup'].get('n', 14), strat['setup'].get('rsi_kind', 'wilder')) if need_rsi else [None]*n

        ex = strat['exit']
        exit_sma_n = None
        if ex['kind'] in ('above_sma', 'below_sma'): exit_sma_n = ex['n']
        ind['sma_x'] = sma(closes, exit_sma_n) if exit_sma_n else [None]*n

        setups = set()
        for i in range(30, n):
            # filtro short: si hay SMA, el precio debe estar DEBAJO (regimen bajista para shortear)
            if f and f['kind'] == 'sma' and (ind['sma_f'][i] is None or closes[i] >= ind['sma_f'][i]): continue
            if setup_short_ok_at(rows, closes, ind, strat['setup'], i):
                setups.add(i)

        trades = []
        i = 0
        while i < n - 1:
            if i in setups:
                s = i
                e = i + 1   # entrada en open siguiente (espejo del long next_open)
                if e >= n: break
                px_in = rows[e]['o']
                slv = strat.get('sl')
                if slv is None: sl = -1.0
                elif slv['mode'] == 'pct':  sl = px_in * (1 + slv['v']/100.0)   # stop ARRIBA para short
                elif slv['mode'] == 'vol14':
                    v = vol14(closes, s)
                    if v is None: i += 1; continue
                    sl = px_in * (1 + slv['mult']*v)
                elif slv['mode'] == 'atr14':
                    a = atr(rows, s)
                    if a is None: i += 1; continue
                    sl = px_in * (1 + slv['mult']*a/px_in)
                else: raise ValueError(slv['mode'])
                tp = ex.get('tp_pct')
                exit_px, exit_i, reason = None, None, None
                j = e
                while j < n:
                    r = rows[j]
                    # exits espejo
                    if ex['kind'] == 'below_sma' and j > e and ind['sma_x'][j-1] is not None and closes[j-1] < ind['sma_x'][j-1]:
                        exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                    if ex['kind'] == 'above_sma' and j > e and ind['sma_x'][j-1] is not None and closes[j-1] > ind['sma_x'][j-1]:
                        exit_px, exit_i, reason = r['o'], j, 'EXIT'; break
                    # SL short: precio SUBE por encima del stop (gap-through pesimista)
                    if sl > 0 and r['h'] >= sl:
                        exit_px = r['o'] if r['o'] > sl else sl
                        exit_i, reason = j, 'SL'; break
                    # TP short: precio baja hasta el target
                    if tp and r['l'] <= px_in * (1 - tp/100.0):
                        exit_px, exit_i, reason = px_in * (1 - tp/100.0), j, 'TP'; break
                    if ex['kind'] == 'max_hold' and j >= e + ex.get('days', 999):
                        exit_px, exit_i, reason = closes[j], j, 'TIME'; break
                    if ex['kind'] == 'tp_sl' and ex.get('max_hold_days') and j >= e + ex['max_hold_days']:
                        exit_px, exit_i, reason = closes[j], j, 'TIME'; break
                    j += 1
                if exit_px is None:
                    exit_px, exit_i, reason = rows[n-1]['c'], n-1, 'OPEN'
                # PnL short: ganas cuando el precio baja
                gross = (1.0 - exit_px/px_in) * 100
                net = (1 - exit_px/px_in - commission * (1 + exit_px/px_in)) * 100
                lev = strat.get('leverage', 1)
                trades.append(dict(entry=rows[e]['date'], exit=rows[exit_i]['date'], reason=reason,
                                   entry_i=e, exit_i=exit_i, px_in=px_in, px_out=exit_px,
                                   gross=gross*lev if lev != 1 else gross, net=net*lev if lev != 1 else net))
                i = exit_i if reason != 'OPEN' else n
            else:
                i += 1

        wins = [t for t in trades if t['gross'] > 0]
        eq_g = eq_n = peak = 1.0; dd = 0.0
        for t in trades:
            eq_g *= (1+t['gross']/100); eq_n *= (1+t['net']/100)
            peak = max(peak, eq_n); dd = max(dd, (peak-eq_n)/peak*100)
        from engine import _mtm_drawdown
        dd, eq_n = _mtm_drawdown(rows, trades, strat.get("leverage", 1), commission, short=True)
        bh = (closes[-1]/max(closes[30], 1)-1)*100
        per_sym[sym] = dict(n=len(trades),
                            wr=100.0*len(wins)/len(trades) if trades else None,
                            ret_gross=(eq_g-1)*100, ret_net=(eq_n-1)*100, dd=dd, bh=bh,
                            avg=sum(t['gross'] for t in trades)/len(trades) if trades else 0.0,
                            open_pos=any(t['reason'] == 'OPEN' for t in trades))
    return per_sym


def agg_geo(per_sym):
    """Media geometrica entre simbolos (convencion leaderboard)."""
    syms = [s for s in per_sym if per_sym[s]['n'] > 0]
    if not syms: return None
    prod_g = prod_n = 1.0; n_tot = 0; wr_num = 0.0; dd_max = 0.0
    for s in syms:
        m = per_sym[s]
        prod_g *= (1 + m['ret_gross']/100); prod_n *= (1 + m['ret_net']/100)
        n_tot += m['n']
        if m.get('wr') is not None: wr_num += m['wr']*m['n']
        dd_max = max(dd_max, m['dd'])
    k = len(syms)
    return {"n": n_tot, "wr": round(wr_num/max(n_tot, 1), 1),
            "ret_gross": round((prod_g**(1/k)-1)*100, 2), "ret_net": round((prod_n**(1/k)-1)*100, 2),
            "dd": round(dd_max, 1)}


if __name__ == '__main__':
    # smoke test: una spec short basica (RSI sobrecompra + exit below_sma)
    import engine
    data = engine.load_universe()
    spec = {"universe": ["SPY", "QQQ"], "filter": None,
            "setup": {"kind": "rsi_ob", "n": 14, "level": 70},
            "entry": "next_open", "exit": {"kind": "below_sma", "n": 5},
            "sl": None, "leverage": 1}
    per = run_short_strategy(spec, data)
    for s, m in per.items():
        print(f"{s}: n={m['n']} wr={m['wr']} net={m['ret_net']:+.1f}% dd={m['dd']}")