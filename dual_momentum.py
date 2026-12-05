#!/usr/bin/env python3
"""Estrategia 2 del diseno factorias: dual_momentum_rotation (Antonacci 2014;
Jegadeesh-Titman 1993; Moskowitz-Ooi-Pedersen 2012).

Rotacion cross-sectional con momentum dual:
  - En cada rebalanceo mensual, rank por retorno de los ultimos M meses con SKIP de 1 mes
    (evita reversión de corto plazo — parte del factor, no parametro libre).
  - Filtro ABSOLUTO: solo entrar si el momentum > 0; si ninguno lo cumple -> efectivo.
  - Mantiene top_n simbolos ponderados eq-peso.

DISENO ANTI-FALLO vs multi.py::rotation (que ya existia):
  1) SKIP-MONTH: multi.py NO lo tiene (usa retorno de la ventana completa, incluido el mes
     reciente — contaminado con reversión de corto plazo). Antonacci/JT lo excluyen.
  2) Fill al OPEN del dia siguiente al signal (multi.py usa close->close, optimista).
  3) Filtro absoluto explicito (cash si momentum <= 0).
  4) Comision por swap real cobrada sobre el notional rotado.

Uso: python3 dual_momentum.py
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, COMMISSION

SYMS = ("SPY", "QQQ", "DIA", "IWM")


def run_dual_mom(data, syms=SYMS, lookback=126, skip=21, rebal_every=21, top_n=1,
                 abs_filter=True, commission=COMMISSION):
    """Rotacion dual momentum con skip-month y fill al open siguiente.

    lookback: dias de trading del ranking (~126 = 6 meses)
    skip:     dias a saltear al final de la ventana (~21 = 1 mes)
    rebal_every: cada cuantos dias rebalancear (~21 = mensual)
    top_n:    cuantos simbolos mantener (eq-peso entre ellos)
    abs_filter: si True, solo entrar con momentum > 0; si ninguno, cash.
    """
    from lab.portfolio import simulate, metrics
    # Maintain the original common-symbol calendar and reporting interface.
    dates = set.intersection(*(set(r['date'] for r in data[s]) for s in syms))
    bars = {s:[r for r in data[s] if r['date'] in dates] for s in syms}
    rule = dict(kind='momentum',lookback=lookback,skip=skip,every=rebal_every,
                top=top_n,absolute=abs_filter)
    book = simulate(bars,rule,fee=commission)
    m = metrics(book)
    dd,cagr = m['dd']*100,m['cagr']*100
    return dict(net=(m['final']-1)*100,cagr=cagr,dd=dd,calmar=cagr/dd if dd else None,
                swaps=sum(bool(r['fills']) for r in book),curve=[(r['date'],r['equity']) for r in book],
                final_eq=m['final'])


def bh_geo(data, syms=SYMS):
    """B&H eq-peso rebalanceado diario (referencia justa para la rotacion)."""
    sets = [set(r['date'] for r in data[s]) for s in syms]
    dates = sorted(set.intersection(*sets))
    px = {s: {r['date']: r['c'] for r in data[s]} for s in syms}
    eq = 1.0; peak = 1.0; dd = 0.0
    w = 1.0 / len(syms)
    for k in range(1, len(dates)):
        d0, d1 = dates[k - 1], dates[k]
        r = sum(w * (px[s][d1] / px[s][d0] - 1) for s in syms)
        eq *= (1 + r)
        peak = max(peak, eq); dd = max(dd, (peak - eq) / peak * 100)
    years = len(dates) / 252.0
    cagr = (eq ** (1 / years) - 1) * 100
    return dict(cagr=cagr, dd=dd, calmar=(cagr / dd if dd > 0 else None))


def main():
    data = load_universe()

    print("== DUAL MOMENTUM — meseta lookback (skip=21, rebal=21, top1, filtro absoluto) ==")
    for lb in (63, 126, 189):
        r = run_dual_mom(data, lookback=lb)
        print(f"  lb={lb:3d}: CAGR={r['cagr']:+6.2f}% dd={r['dd']:5.1f}% "
              f"calmar={(r['calmar'] or 999):5.2f} swaps={r['swaps']}")

    print("\n== top_n y filtro absoluto (lb=126) ==")
    for tn in (1, 2):
        for af in (True, False):
            r = run_dual_mom(data, lookback=126, top_n=tn, abs_filter=af)
            print(f"  top{tn} abs={'si' if af else 'no'}: CAGR={r['cagr']:+6.2f}% dd={r['dd']:5.1f}% "
                  f"calmar={(r['calmar'] or 999):5.2f} swaps={r['swaps']}")

    print("\n== skip-month: con vs sin (lb=126, top1, abs) ==")
    for sk in (0, 21):
        r = run_dual_mom(data, lookback=126, skip=sk)
        print(f"  skip={sk:2d}: CAGR={r['cagr']:+6.2f}% dd={r['dd']:5.1f}% calmar={(r['calmar'] or 999):5.2f}")

    b = bh_geo(data)
    print(f"\n== B&H eq-peso referencia: CAGR={b['cagr']:+6.2f}% dd={b['dd']:5.1f}% calmar={(b['calmar'] or 999):5.2f} ==")

    print("\n== WALK-FORWARD (lb=126, skip=21, top1, abs) ==")
    for tag, y0, y1 in (("W1", 2011, 2015), ("W2", 2016, 2020), ("W3", 2021, 2026)):
        sl = {k: [r for r in v if y0 <= int(r['date'][:4]) <= y1] for k, v in data.items()}
        r = run_dual_mom(sl)
        bb = bh_geo(sl)
        print(f"  {tag}: CAGR={r['cagr']:+6.2f}% dd={r['dd']:5.1f}% calmar={(r['calmar'] or 999):5.2f} "
              f"swaps={r['swaps']} | BH eq-peso: CAGR={bb['cagr']:+6.2f}% dd={bb['dd']:5.1f}%")

    print("\n== STRESS DE COSTES (lb=126, top1, abs) ==")
    for comm in (0.0005, 0.0015, 0.0030):
        r = run_dual_mom(data, lookback=126, commission=comm)
        print(f"  comision={comm*10000:.0f}bps/lado: CAGR={r['cagr']:+6.2f}% dd={r['dd']:5.1f}% "
              f"calmar={(r['calmar'] or 999):5.2f}")


if __name__ == "__main__":
    main()