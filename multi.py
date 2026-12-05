"""Motores nuevos para el caza-estrategias:

1) rotacion.py  — dual momentum / rotación multi-ETF (Antonacci y variantes):
   cada N días de rebalanceo se mantiene el ETF con mayor retorno a M miradas
   (o efectivo si ninguno supera al bono/umbral). Comisión por cambio.

2) calendario.py — efectos de calendario: Turnaround Tuesday, enero, fin de mes,
   "sell in May", día del descuento del mercado, overnight vs close-to-close.

Todos comparten el formato data {sym: rows} de engine.load_csv y la comisión 0.05%/lado.
"""
import os
from engine import load_universe, COMMISSION

SYMS = ("SPY", "QQQ", "DIA", "IWM")


def _dates_aligned(data, syms):
    """Fechas comunes a todos los símbolos elegidos."""
    sets = [set(r['date'] for r in data[s]) for s in syms]
    common = set.intersection(*sets)
    return sorted(common)


# ---------------- rotación dual momentum ----------------

def rotation(data, lookback=203, rebal_days=21, top_n=1, threshold=None, syms=SYMS):
    """lookback en días de trading (~6/12 meses), umbral: None|0.0 (cash si nadie supera).
    Compra open del día de rebalanceo el mejor ETF; vende si cae fuera del top o bajo umbral."""
    dates = _dates_aligned(data, syms)
    px = {s: {r['date']: r for r in data[s]} for s in syms}
    cash = 1.0
    peak = 1.0; dd = 0.0
    held = []          # lista de sym en posición
    trades = 0
    for k in range(lookback, len(dates)):
        d0 = dates[k]
        if (k - lookback) % rebal_days == 0:
            prev = dates[k - lookback]
            mom = {}
            for s in syms:
                mom[s] = px[s][d0]['c'] / px[s][prev]['c'] - 1
            ranked = sorted(syms, key=lambda s: -mom[s])
            want = [s for s in ranked[:top_n] if (threshold is None or mom[s] > threshold)]
            if set(want) != set(held):
                trades += 1
                cash *= (1 - COMMISSION * 2) ** max(1, len(set(want) ^ set(held)))
                held = want
        # retorno del día d0->d0+1 con la posición vigente (compra/venta al open aprox por close de d0)
        if k + 1 < len(dates):
            d1 = dates[k + 1]
            r_period = sum(px[s][d1]['c'] / px[s][d0]['c'] - 1 for s in held) / len(held) if held else 0.0
            cash *= (1 + r_period)
        peak = max(peak, cash); dd = max(dd, (peak - cash) / peak * 100)
    return dict(ret=(cash - 1) * 100, dd=dd, rebalances=trades, top_n=top_n, lookback=lookback, rebal=rebal_days)


# ---------------- calendario ----------------

def calendar_rule(data, sym, rule, sl=None):
    """rule: función(d_idx, weekday, day_of_month, month, rows)->'buy'|None.
    Compra open si None->buy; sale open cuando pasa a None. Devuelve métricas."""
    rows = data[sym]
    n = len(rows)
    in_pos = False
    px_in = 0.0
    eq = peak = 1.0; dd = 0.0
    trades = []
    for i, r in enumerate(rows):
        y, m, d = int(r['date'][:4]), int(r['date'][5:7]), int(r['date'][8:10])
        wd = _weekday(y, m, d)
        dom_from_end = _days_left_in_month(y, m, d)
        sig = rule(i, wd, dom_from_end, m, rows[i])
        if not in_pos and sig == 'buy' and i < n - 1:
            px_in = r['o']
            in_pos = True
        elif in_pos and (sig != 'buy' or i == n - 1):
            exit_px = rows[min(i + 1, n - 1)]['o'] if sig != 'buy' else r['c']
            gross = exit_px / px_in - 1
            net = ((exit_px * (1 - COMMISSION)) / (px_in / (1 - COMMISSION))) - 1
            trades.append(net)
            eq *= (1 + net)
            peak = max(peak, eq); dd = max(dd, (peak - eq) / peak * 100)
            in_pos = False
    wins = sum(1 for t in trades if t > 0)
    return dict(n=len(trades), wr=round(100.0 * wins / len(trades), 1) if trades else None,
                net=(eq - 1) * 100, dd=dd)


def _weekday(y, m, d):
    import datetime
    return datetime.date(y, m, d).weekday()  # 0=lun


def _days_left_in_month(y, m, d):
    import datetime
    if m == 12: nxt = datetime.date(y + 1, 1, 1)
    else: nxt = datetime.date(y, m + 1, 1)
    return (nxt - datetime.date(y, m, d)).days - 1


# reglas concretas
R_TURNAROUND_TUE = lambda i, wd, dl, mo, r: 'buy' if wd == 1 else None      # comprar martes, vender miércoles open (aprox: solo martes en posición)
def turnaround_tue(i, wd, dl, mo, r):
    return 'buy' if wd in (1,) else None


def overnight_only(i, wd, dl, mo, r):
    # placeholder: se modela aparte en overnight_vs_ctc()
    return None

R_JANUARY = lambda i, wd, dl, mo, r: 'buy' if mo == 1 else None
R_MONTH_END = lambda i, wd, dl, mo, r: 'buy' if dl <= 2 else None           # últimos 3 días del mes (dl=0..2)
R_SELL_IN_MAY = lambda i, wd, dl, mo, r: ('buy' if mo <= 4 or mo >= 11 else None)
R_WEEKNEND_FLAT = R_SELL_IN_MAY  # placeholder no usado


def overnight_vs_ctc(data, sym):
    """Descompone B&H en retorno overnight (close->open) vs intradía (open->close), compuesto."""
    rows = data[sym]
    on = 1.0; id_ = 1.0
    for i in range(1, len(rows)):
        on *= rows[i]['o'] / rows[i - 1]['c']
        id_ *= rows[i]['c'] / rows[i]['o']
    return dict(overnight=(on - 1) * 100, intraday=(id_ - 1) * 100,
                cagr_on=((on) ** (252.0 / len(rows)) - 1) * 100,
                cagr_id=((id_) ** (252.0 / len(rows)) - 1) * 100)


if __name__ == '__main__':
    data = load_universe()

    print("== ROTACION dual momentum (net %, DD %) ==")
    for lb in (63, 126, 203):          # ~3m, 6m, ~10m
        for rebal in (5, 21):
            r = rotation(data, lookback=lb, rebal_days=rebal, top_n=1)
            print(f"lb={lb:3d} rebal={rebal:2d} top1 : net {r['ret']:+8.0f}% dd {r['dd']:5.1f}% swaps {r['rebalances']}")

    print("\n== ROTACION con umbral cash (solo si mejor ETF > 0) ==")
    for lb in (63, 126, 203):
        r = rotation(data, lookback=lb, rebal_days=21, top_n=1, threshold=0.0)
        print(f"lb={lb:3d} : net {r['ret']:+8.0f}% dd {r['dd']:5.1f}% swaps {r['rebalances']}")

    print("\n== ROTACION top2 con umbral cash ==")
    for lb in (63, 126, 203):
        r = rotation(data, lookback=lb, rebal_days=21, top_n=2, threshold=0.0)
        print(f"lb={lb:3d} : net {r['ret']:+8.0f}% dd {r['dd']:5.1f}% swaps {r['rebalances']}")

    print("\n== ROTACION top2 (mitad en cada uno) ==")
    for lb in (126, 203):
        r = rotation(data, lookback=lb, rebal_days=21, top_n=2)
        print(f"lb={lb:3d} top2 : net {r['ret']:+8.0f}% dd {r['dd']:5.1f}% swaps {r['rebalances']}")

    print("\n== SPLIT IS/OOS rotación lb=203 rebal=21 (corte 2016) ==")
    d_is = {s: [r for r in data[s] if int(r['date'][:4]) < 2016] for s in SYMS}
    d_oos = {s: [r for r in data[s] if int(r['date'][:4]) >= 2016] for s in SYMS}
    for tag, dd_ in (("IS ", d_is), ("OOS", d_oos)):
        a = rotation(dd_, lookback=203, rebal_days=21, top_n=2)
        b = rotation(dd_, lookback=203, rebal_days=21, top_n=1, threshold=0.0)
        bh = 1.0
        for r in d_oos["SPY"] if tag == "OOS" else d_is["SPY"]: pass
        print(f"{tag}: top2 net {a['ret']:+7.0f}% dd {a['dd']:5.1f}% | umbral-cash net {b['ret']:+7.0f}% dd {b['dd']:5.1f}%")

    print("\n== CALENDARIO (SPY) ==")
    for name, rule in (("TurnaroundTuesday", turnaround_tue), ("Enero", R_JANUARY),
                       ("FinDeMes(3d)", R_MONTH_END), ("Nov-Apr(May-Oct fuera)", R_SELL_IN_MAY)):
        r = calendar_rule(data, "SPY", rule)
        print(f"{name:24s} n={r['n']:5d} wr={str(r['wr']):>5s}% net {r['net']:+8.0f}% dd {r['dd']:5.1f}%")

    print("\n== OVERNIGHT vs INTRADIA (compuesto 2000-2026) ==")
    for s in SYMS:
        r = overnight_vs_ctc(data, s)
        print(f"{s}: overnight {r['overnight']:+9.0f}% (CAGR {r['cagr_on']:.1f}%) | intradia {r['intraday']:+8.0f}% (CAGR {r['cagr_id']:.1f}%)")
