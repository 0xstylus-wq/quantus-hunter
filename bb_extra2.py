#!/usr/bin/env python3
"""Estrategias adicionales de fuentes web 2026 (substack QuantifiedStrategies '20 rule-based',
reddit, x.com/QuantifiedStrat): IBS, Williams %R, Stochastic, CMO. Specs ejecutables."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def willr(rows, i, n=14):
    if i < n - 1: return None
    hh = max(r['h'] for r in rows[i-n+1:i+1])
    ll = min(r['l'] for r in rows[i-n+1:i+1])
    if hh == ll: return None
    return (hh - rows[i]['c']) / (hh - ll) * 100  # 0=arriba, 100=abajo


def willr_n(rows, i, n):
    """Williams %R con periodo parametrizable (fix audit fidelidad 2026-12-04: 
    la fila 'WilliamsR5 QQQ' del leaderboard era un proxy lowest_close, no Williams %R real)."""
    return willr(rows, i, n)


def stoch_k(rows, i, n=14):
    return willr(rows, i, n)  # %K bruto = 100 - Williams%R; usamos willr y umbral invertido


def cmo(closes, i, n=14):
    if i < n: return None
    up = dn = 0.0
    for j in range(i-n+1, i+1):
        d = closes[j] - closes[j-1]
        if d > 0: up += d
        elif d < 0: dn -= d
    if up + dn == 0: return None
    return (up - dn) / (up + dn) * 100


def ibs(rows, i):
    r = rows[i]
    if r['h'] == r['l']: return None
    return (r['c'] - r['l']) / (r['h'] - r['l'])


BB_CATALOG = {
    # IBS: comprar si el cierre está pegado al mínimo del día, salir al cerrar cerca del máximo.
    "ibs_buy01_exit07": dict(bb_kind='ibs', buy_below=0.15, exit_above=0.7, trend=True),
    "ibs_buy02_exit08_notrend": dict(bb_kind='ibs', buy_below=0.2, exit_above=0.8, trend=False),

    # Williams %R extremo (comprar sobreventa <-80 => willr>80), salir al cruzar media 5.
    "willr80_exit_sma5": dict(bb_kind='willr', buy_above=80, exit_sma=5, trend=True),
    "willr90_exit_sma10": dict(bb_kind='willr', buy_above=90, exit_sma=10, trend=True),

    # Williams %R(5) real (fix audit fidelidad 2026-12-04): la fila 'WilliamsR5 QQQ' del
    # leaderboard era un proxy lowest_close n=5 sobre cierres. Esta es la formula autentica
    # de QS: (HH−C)/(HH−LL) con high/low reales, periodo 5. Comparar contra el proxy.
    "willr5_90_exit_sma5": dict(bb_kind='willr', buy_above=90, exit_sma=5, trend=False, willr_n=5),

    # CMO (Chande Momentum) negativo extremo, salida en cero.
    "cmo_neg60_exit_pos": dict(bb_kind='cmo', buy_below=-60, exit_sign=+1, trend=False),
    "cmo_neg40_exit_pos_trend": dict(bb_kind='cmo', buy_below=-40, exit_sign=+1, trend=True),

    # Bollinger post viral r/algotrading dic-2026 ("Surviving 2008 y 2022 con DD 10%"):
    # compra cierre < banda inferior(20,2); variantes de salida middle vs upper.
    "bb20_2_exit_mid": dict(bb_kind='bollinger', k_buy=2.0, k_exit=0.0),
    "bb20_2_trend_exit_mid": dict(bb_kind='bollinger', k_buy=2.0, k_exit=0.0, trend=True),
    "bb20_2_trend_exit_upper": dict(bb_kind='bollinger', k_buy=2.0, k_exit=2.0, trend=True),
}

COMMISSION = 0.001   # redefinida abajo: usar la del motor para que el leaderboard sea comparable
from engine import COMMISSION as _ENG_COMMISSION      # fees unificados 5bps (audit multiagente F1)
COMMISSION = _ENG_COMMISSION


def _sma(v, n):
    out = [None]*len(v); s = 0.0
    for i, x in enumerate(v):
        s += x
        if i >= n: s -= v[i-n]
        if i >= n-1: out[i] = s/n
    return out


def run_bb_kind(rows, buy_sig_fn, exit_fn):
    """buy_sig_fn(i)->bool en cierre i; entrada open i+1. exit_fn(j, closes)->bool => salida open j (o close final).

    FIX P0-1 2026-12-05: el drawdown se mide mark-to-market diario sobre la curva de
    equity completa (engine._mtm_drawdown), no solo en las fronteras de trade. Antes este
    runner reportaba dd de frontera y sus filas del leaderboard quedaban infladas respecto
    del engine corregido. Se conservan las claves históricas y se agregan:
      dd_exit_only -> convención vieja (comparabilidad con artefactos publicados)
      trades       -> con entry_i/exit_i/px_in para reconstruir la curva diaria
    """
    from engine import _mtm_drawdown
    closes = [r['c'] for r in rows]
    trades = []
    i = 30
    while i < len(rows) - 1:
        if buy_sig_fn(i):
            e = i + 1
            px_in = rows[e]['o']
            exit_px, exit_i = None, None
            j = e
            while j < len(rows):
                if j > e and exit_fn(j-1, closes):
                    exit_px, exit_i = rows[j]['o'], j; break
                j += 1
            reason = 'EXIT' if exit_px is not None else 'OPEN'
            if exit_px is None:
                exit_px, exit_i = rows[-1]['c'], len(rows)-1
            gross = (exit_px/px_in - 1)*100
            net = ((exit_px*(1-COMMISSION))/(px_in/(1-COMMISSION)) - 1)*100
            trades.append(dict(entry=rows[e]['date'], exit=rows[exit_i]['date'], gross=gross, net=net,
                               entry_i=e, exit_i=exit_i, px_in=px_in, reason=reason))
            i = exit_i + 1
        else:
            i += 1
    wins = [t for t in trades if t['gross'] > 0]
    eqg = eqn = peak = 1.0; dd_exit_only = 0.0
    for t in trades:
        eqg *= (1+t['gross']/100); eqn *= (1+t['net']/100)
        peak = max(peak, eqn); dd_exit_only = max(dd_exit_only, (peak-eqn)/peak*100)
    dd_mtm, eq_n = _mtm_drawdown(rows, trades, 1, COMMISSION)
    return dict(n=len(trades), wr=round(100.0*len(wins)/len(trades), 1) if trades else None,
                gross=round((eqg-1)*100, 1), net=round((eqn-1)*100, 1), dd=round(dd_mtm, 1),
                dd_exit_only=round(dd_exit_only, 2), eq_final=eq_n, trades=trades)


def daily_equity(rows, trades):
    """Curva de equity neta diaria (mark-to-market al cierre, comisión en la salida).

    Misma convención que engine._mtm_drawdown —la comisión se aplica a cada marca mientras
    la posición está abierta— pero expone la curva completa para que el ranking u10 construya
    carteras diarias comparables entre runners. Fuera de posición el patrimonio queda en
    efectivo y no rinde (convención del motor; ver P1-2).
    """
    n = len(rows)
    eq = [None] * n          # None = barra sin marcar todavía (fuera de posición)
    level = 1.0
    for t in trades:
        entry_equity = level
        for i in range(t['entry_i'], t['exit_i'] + 1):
            if i == t['exit_i']:
                value = entry_equity * (1 + t['net'] / 100)
            else:
                ratio = rows[i]['c'] / t['px_in']
                value = entry_equity * ratio * (1 - COMMISSION)
            eq[i] = value
        level = entry_equity * (1 + t['net'] / 100)
    # Barras sin marcar: antes de la primera entrada y entre trades, al nivel vigente.
    carried = 1.0
    for i in range(n):
        if eq[i] is None:
            eq[i] = carried
        else:
            carried = eq[i]
    return eq


def make_fns(spec):
    closes = None  # se pasa por closure en run
    kind = spec['bb_kind']

    def build(rows):
        cl = [r['c'] for r in rows]
        sma200 = _sma(cl, 200) if spec.get('trend') else None
        if kind == 'ibs':
            def buy(i):
                v = ibs(rows, i)
                ok = v is not None and v < spec['buy_below']
                if spec.get('trend'): ok = ok and sma200[i] and cl[i] > sma200[i]
                return ok
            def ex(j, _):
                v = ibs(rows, j)
                return v is not None and v > spec['exit_above']
        elif kind == 'willr':
            smax = _sma(cl, spec['exit_sma'])
            wr_n = spec.get('willr_n', 14)   # periodo parametrizable (default 14 = QS clasico)
            def buy(i):
                v = willr(rows, i, wr_n)
                ok = v is not None and v >= spec['buy_above']
                if spec.get('trend'): ok = ok and sma200[i] and cl[i] > sma200[i]
                return ok
            def ex(j, c):
                return smax[j] is not None and c[j] > smax[j]
        elif kind == 'cmo':
            def buy(i):
                v = cmo(cl, i)
                return v is not None and v <= spec['buy_below']
            def ex(j, c):
                v = cmo(cl, j)
                return v is not None and v >= 0
        elif kind == 'bollinger':
            # banda de Bollinger clasica (20, k): compra cierre < linea inferior,
            # salida cierre > media (k=0 -> middle) o banda superior. Opcional filtro SMA200.
            m = _sma(cl, spec.get('n', 20))
            dev = []
            import math as _m
            for i in range(len(cl)):
                if m[i] is None:
                    dev.append(None); continue
                w = cl[i-spec.get('n', 20)+1:i+1]
                sd = _m.sqrt(sum((x-m[i])**2 for x in w)/len(w))
                dev.append(sd)
            k_buy, k_exit = spec['k_buy'], spec.get('k_exit', 0.0)

            def buy(i):
                if m[i] is None: return False
                ok = cl[i] < m[i] - k_buy*dev[i]
                if spec.get('trend'): ok = ok and cl[i] > (sma200[i] or 1e18)
                return ok

            def ex(j, c):
                if m[j] is None: return False
                return c[j] > m[j] + k_exit*dev[j]
        else:
            raise ValueError(kind)
        return buy, ex
    return build


if __name__ == '__main__':
    from engine import load_universe
    data = load_universe()
    for name, spec in BB_CATALOG.items():
        line = [name]
        prod = 1.0; tot_n = 0
        for sym in ("SPY", "QQQ", "DIA", "IWM"):
            buy, ex = make_fns(spec)(data[sym])
            r = run_bb_kind(data[sym], buy, ex)
            prod *= (1 + r['net']/100); tot_n += r['n']
            line.append(f"{sym}:n{r['n']}/wr{r['wr']}/net{r['net']:+.0f}")
        print(" | ".join(line), f"|| geo net {((prod**0.25)-1)*100:+.0f}%")
