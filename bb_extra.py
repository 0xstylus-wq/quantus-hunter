#!/usr/bin/env python3
"""Motor genérico: Bollinger band mean-reversion (regla viral de reddit 2026:
'Surviving 2008 and 2022 with a 10% Drawdown' — comprar bajo banda inferior, salir al cerrar
sobre la media móvil central). Se suma al catálogo vía run_all."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, _split, COMMISSION   # fees unificados 5bps (audit multiagente F1)



def sma_series(v, n):
    out = [None] * len(v)
    s = 0.0
    for i, x in enumerate(v):
        s += x
        if i >= n: s -= v[i - n]
        if i >= n - 1: out[i] = s / n
    return out


def std_series(v, n):
    m = sma_series(v, n)
    out = [None] * len(v)
    for i in range(n - 1, len(v)):
        var = sum((x - m[i]) ** 2 for x in v[i - n + 1:i + 1]) / (n - 1)
        out[i] = var ** 0.5
    return out


def bb_reversion(rows, n=20, k=2.0, trend=None, sl_pct=None):
    """Compra open siguiente si close < SMA(n)-k*std; sale open siguiente tras close > SMA(n)."""
    closes = [r['c'] for r in rows]
    m = sma_series(closes, n)
    sd = std_series(closes, n)
    trend_sma = sma_series(closes, 200) if trend else None
    trades = []
    i = n + 1
    while i < len(rows) - 1:
        buy_sig = m[i] and closes[i] < m[i] - k * sd[i]
        if trend_sma and not (trend_sma[i] and closes[i] > trend_sma[i]):
            buy_sig = False
        if buy_sig:
            e = i + 1
            px_in = rows[e]['o']
            sl = px_in * (1 - sl_pct / 100) if sl_pct else None
            exit_px, exit_i = None, None
            j = e
            while j < len(rows):
                rj = rows[j]
                if sl and rj['l'] <= sl:
                    exit_px, exit_i = sl, j; break
                if j > e and m[j - 1] and closes[j - 1] > m[j - 1]:
                    exit_px, exit_i = rj['o'], j; break
                j += 1
            if exit_px is None:
                exit_px, exit_i = rows[-1]['c'], len(rows) - 1
            gross = (exit_px / px_in - 1) * 100
            net = ((exit_px * (1 - COMMISSION)) / (px_in / (1 - COMMISSION)) - 1) * 100
            trades.append(dict(gross=gross, net=net))

            i = exit_i + 1
        else:
            i += 1
    wins = [t for t in trades if t['gross'] > 0]
    eqg = eqn = peak = 1.0; dd = 0.0
    for t in trades:
        eqg *= (1 + t['gross'] / 100); eqn *= (1 + t['net'] / 100)
        peak = max(peak, eqn); dd = max(dd, (peak - eqn) / peak * 100)
    return dict(n=len(trades), wr=round(100.0 * len(wins) / len(trades), 1) if trades else None,
                gross=round((eqg - 1) * 100, 1), net=round((eqn - 1) * 100, 1), dd=round(dd, 1))


if __name__ == '__main__':
    data = load_universe()
    variants = [
        ("bb20_k2_trend", dict(n=20, k=2.0, trend=True)),
        ("bb20_k2_notrend", dict(n=20, k=2.0, trend=False)),
        ("bb20_k15_trend", dict(n=20, k=1.5, trend=True)),
        ("bb20_k3_trend", dict(n=20, k=3.0, trend=True)),
        ("bb20_k2_sl7", dict(n=20, k=2.0, trend=True, sl_pct=7)),
    ]
    for name, kw in variants:
        line = [name]
        for sym in ("SPY", "QQQ", "DIA", "IWM"):
            r = bb_reversion(data[sym], **kw)
            line.append(f"{sym}:n{r['n']}/wr{r['wr']}/net{r['net']:+.0f}/dd{r['dd']}")
        print(" | ".join(line))
