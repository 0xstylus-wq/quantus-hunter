#!/usr/bin/env python3
"""Estrategia 1 del diseno factorias: vol_target_core (Moreira & Muir 2017, JF).

Nucleo con exposicion gestionada por volatilidad realizada:
    lev_t = clip(sigma_objetivo / sigma_realizada_21d(t-1), 0.0, cap)
aplicada al retorno del dia t (decision con dato de t-1 -> SIN lookahead).

DISENO ANTI-FALLO:
  - La vol se calcula con cierres hasta t-1 inclusive (el peso del dia t se decide
    ANTES de conocer el retorno de t). Verificado por test de desplazamiento.
  - No modifica engine.py: es un runner dedicado que consume load_universe().
  - Meseta obligatoria: sigma_objetivo {8,10,12,15}% — si solo un punto funciona, descartar.

Uso: python3 vol_target.py
"""
import os, sys, math, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, COMMISSION

SYMS = ("SPY", "QQQ", "DIA", "IWM")


def realized_vol(closes, i, window=21):
    """Vol diaria realizada (std de retornos simples) usando cierres hasta i INCLUSIVE.
    Devuelve None si no hay historia suficiente."""
    if i < window:
        return None
    rets = [closes[j] / closes[j - 1] - 1 for j in range(i - window + 1, i + 1)]
    mu = sum(rets) / len(rets)
    var = sum((x - mu) ** 2 for x in rets) / (len(rets) - 1)
    return math.sqrt(var)


def run_vol_target(data, sym, target_vol=0.12, window=21, cap=2.0, sma_filter=None,
                   commission=COMMISSION):
    """Corre el nucleo vol-target sobre un simbolo. Devuelve metricas + curva diaria.

    Parametros:
      target_vol : vol anual objetivo (p.ej. 0.12 = 12%)
      window     : ventana de la vol realizada en dias de trading
      cap        : apalancamiento maximo (usuario: max x2)
      sma_filter : None | n -> si se da, solo estar invertido con close > SMA(n)
    """
    rows = data[sym]
    closes = [r['c'] for r in rows]
    opens = [r['o'] for r in rows]
    dates = [r['date'] for r in rows]
    n = len(rows)

    sma_f = None
    if sma_filter:
        sma_f = [None] * n
        for i in range(sma_filter - 1, n):
            sma_f[i] = sum(closes[i - sma_filter + 1:i + 1]) / sma_filter

    # peso del dia i se decide con vol hasta i-1 (SIN lookahead)
    eq = 1.0
    peak = 1.0
    dd = 0.0
    curve = []          # (fecha, eq, lev)
    lev_hist = []
    costs_paid = 0.0
    prev_lev = None

    for i in range(1, n):
        v = realized_vol(closes, i - 1, window)     # vol hasta el dia ANTERIOR
        if v is None or v <= 0:
            lev = 0.0
        else:
            sigma_d = v                              # vol diaria ~ vol anual/sqrt(252)? NO:
            # la vol realizada de retornos DIARIOS es ya diaria; annualizar:
            sigma_ann = v * math.sqrt(252)
            lev = min(cap, max(0.0, target_vol / sigma_ann)) if sigma_ann > 0 else 0.0

        # filtro de regimen opcional (close de i-1 > SMA(n)): decision sin lookahead
        if sma_f and (sma_f[i - 1] is None or closes[i - 1] <= sma_f[i - 1]):
            lev = 0.0

        r_day = closes[i] / closes[i - 1] - 1
        gross = lev * r_day

        # coste por cambio de exposicion (rebalanceo): |lev_new - lev_old| * comision
        if prev_lev is not None:
            turnover = abs(lev - prev_lev)
            cost = turnover * commission * 2   # ida y vuelta aprox por el tramo nuevo
            gross -= cost
            costs_paid += cost

        eq *= (1 + gross)
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak * 100)
        curve.append((dates[i], eq, lev))
        lev_hist.append(lev)
        prev_lev = lev

    years = n / 252.0
    cagr = (eq ** (1 / years) - 1) * 100 if eq > 0 else -100
    avg_lev = sum(lev_hist) / len(lev_hist) if lev_hist else 0
    return dict(sym=sym, net=(eq - 1) * 100, cagr=cagr, dd=dd,
                calmar=(cagr / dd if dd > 0 else None), avg_lev=avg_lev,
                costs=costs_paid * 100, curve=curve, final_eq=eq)


def bh_metrics(data, sym):
    rows = data[sym]
    closes = [r['c'] for r in rows]
    n = len(rows)
    eq = closes[-1] / closes[0]
    peak = closes[0]; dd = 0.0
    for c in closes:
        peak = max(peak, c); dd = max(dd, (peak - c) / peak * 100)
    years = n / 252.0
    cagr = (eq ** (1 / years) - 1) * 100
    return dict(cagr=cagr, dd=dd, calmar=(cagr / dd if dd > 0 else None))


def main():
    data = load_universe()

    print("== VOL TARGET CORE — meseta sigma_objetivo (cap x2, sin filtro) ==")
    print(f"{'target':>7s} {'sim':4s} {'CAGR%':>7s} {'dd%':>6s} {'calmar':>7s} {'lev_med':>7s}")
    grid = {}
    for tv in (0.08, 0.10, 0.12, 0.15):
        row = []
        for sym in SYMS:
            m = run_vol_target(data, sym, target_vol=tv)
            row.append(m)
        grid[tv] = row
        # agregado geo entre simbolos:
        prod = 1.0
        for m in row:
            prod *= (1 + m['cagr'] / 100)
        geo = (prod ** (1 / len(row)) - 1) * 100
        max_dd = max(m['dd'] for m in row)
        avg_lev = sum(m['avg_lev'] for m in row) / len(row)
        print(f"{tv*100:6.0f}%  GEO   {geo:+7.2f} {max_dd:6.1f} {geo/max_dd if max_dd>0 else 999:7.2f} {avg_lev:7.2f}")
        for m in row:
            print(f"{'':7s} {m['sym']:4s} {m['cagr']:+7.2f} {m['dd']:6.1f} "
                  f"{(m['calmar'] or 999):7.2f} {m['avg_lev']:7.2f}")

    print("\n== B&H REFERENCIA ==")
    for sym in SYMS:
        b = bh_metrics(data, sym)
        print(f"{'B&H':>7s} {sym:4s} {b['cagr']:+7.2f} {b['dd']:6.1f} {(b['calmar'] or 999):7.2f}")

    print("\n== WALK-FORWARD (target 12%, cap x2) ==")
    for tag, y0, y1 in (("W1", 2011, 2015), ("W2", 2016, 2020), ("W3", 2021, 2026)):
        sl = {k: [r for r in v if y0 <= int(r['date'][:4]) <= y1] for k, v in data.items()}
        line = f"  {tag}:"
        for sym in SYMS:
            m = run_vol_target(sl, sym, target_vol=0.12)
            b = bh_metrics(sl, sym)
            line += (f" {sym}: CAGR={m['cagr']:+5.1f}% dd={m['dd']:4.1f}%"
                     f"(BH {b['cagr']:+5.1f}%/{b['dd']:4.1f}%)")
        print(line)

    print("\n== CON FILTRO SMA200 (variante del diseno) ==")
    for sym in SYMS:
        m = run_vol_target(data, sym, target_vol=0.12, sma_filter=200)
        b = bh_metrics(data, sym)
        print(f"  {sym}: CAGR={m['cagr']:+6.2f}% dd={m['dd']:5.1f}% calmar={(m['calmar'] or 999):5.2f} "
              f"| BH calmar {(b['calmar'] or 999):5.2f}")


if __name__ == "__main__":
    main()