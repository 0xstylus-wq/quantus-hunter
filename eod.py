"""End-of-day / overnight family, backtested properly (Agent C).

Familia: "comprar al cierre i, vender al open de i+1" -> captura el tramo
overnight que mide multi.overnight_vs_ctc. Aqui se paga COMISION por LADO en
CADA noche (2 lados x n noches) y se rellena de forma pesimista:
  - entrada = adjclose del dia i (el cierre real, no un supuesto fill mejor)
  - salida  = open ajustado del siguiente dia de trading EXISTENTE. Si hay hueco
    de varios dias festivos, el "overnight" captura tambien ese salto: se marca
    como night_gap>1 para poder excluirlo (variante conservadora).

Modelos:
  T1 naive      : todas las noches
  T2 regime     : close>SMA50 | close>SMA200 | SMA50>SMA200 | close>SMA200 y RSI14>50
  T3 dip        : noche solo si cierre_i < cierre_{i-1} (con y sin filtro SMA200)
  T4 calendario : (a) lunes-open -> viernes-close; (b) todas las noches menos las de finde
  T5 piernas    : perna complementaria (intraday plano-de-noche / overnight plano-de-dia)
  T6 IS/OOS     : corte por anio 2016 sobre los 3 mejores variantes de T2-T4

Todo net_geo = media geometrica de la curva neta de los 4 ETFs.
Volcado JSON: cache/eod_results.json
"""
import os, json, datetime
from engine import load_universe, COMMISSION, sma as _sma_engine

SYMS = ("SPY", "QQQ", "DIA", "IWM")
CACHE = os.path.join(os.path.dirname(__file__), "cache")
OUT = os.path.join(CACHE, "eod_results.json")
SPLIT = 2016


# ---------------- indicadores locales (no se toca engine.py) ----------------

def sma(vals, n):
    out = [None] * len(vals)
    s = 0.0
    for i, x in enumerate(vals):
        s += x
        if i >= n:
            s -= vals[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def rsi(closes, n=14):
    """Wilder RSI clasico; None hasta la vela n."""
    out = [None] * len(closes)
    g = l = 0.0
    ag = al = None
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        if i <= n:
            g += max(d, 0.0)
            l += max(-d, 0.0)
            if i == n:
                ag, al = g / n, l / n
                out[i] = 100.0 - 100.0 / (1 + ag / al) if al else 100.0
        else:
            ag = (ag * (n - 1) + max(d, 0.0)) / n
            al = (al * (n - 1) + max(-d, 0.0)) / n
            out[i] = 100.0 - 100.0 / (1 + ag / al) if al else 100.0
    return out


def weekday(dstr):
    y, m, d = int(dstr[:4]), int(dstr[5:7]), int(dstr[8:10])
    return datetime.date(y, m, d).weekday()          # 0=lun .. 4=vie


# ---------------- nucleo de backtest overnight ----------------

def _net_leg(px_out, px_in, comm):
    """Relleno pesimista: se compra caro y se vende con deslizamiento."""
    return (px_out * (1 - comm)) / (px_in / (1 - comm)) - 1.0


def backtest(rows, gate=None, comm=COMMISSION, warmup=200, max_gap=99):
    """Curva de equity nocturna: posicion solo entre close_i y open_{i+1}.

    gate(i)->bool decide si se esta en posicion EN el cierre i (debe poder
    calcularse con datos visibles hasta el cierre i). warmup evita indicadores
    incompletos. max_gap excluye noches con >max_gap dias de calendario.
    """
    n = len(rows)
    eq = peak = 1.0
    dd = 0.0
    gross_eq = 1.0
    nights = []
    for i in range(warmup, n - 1):
        if not gate(i):
            continue
        gap = (datetime.date.fromisoformat(rows[i + 1]['date'])
               - datetime.date.fromisoformat(rows[i]['date'])).days
        if gap > max_gap:
            continue
        r_net = _net_leg(rows[i + 1]['o'], rows[i]['c'], comm)
        r_gross = rows[i + 1]['o'] / rows[i]['c'] - 1.0
        nights.append((rows[i]['date'], r_net, gap))
        eq *= (1 + r_net)
        gross_eq *= (1 + r_gross)
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak * 100)
    wins = sum(1 for _, r, _ in nights if r > 0)
    return dict(n=len(nights), wr=round(100.0 * wins / len(nights), 1) if nights else None,
                net=(eq - 1) * 100, gross=(gross_eq - 1) * 100, dd=dd,
                cost_pct=round(100 * (2 * comm * len(nights)), 2))


def backtest_leg(rows, leg="intraday", gate=None, comm=COMMISSION, warmup=200):
    """Perna complementaria. intraday: plano de noche, largo open_i->close_i.
    overnight_flat_day: identico a backtest (para comparar piernas)."""
    n = len(rows)
    eq = peak = 1.0
    dd = 0.0
    trades = []
    for i in range(warmup, n):
        if leg == "intraday":
            px_in, px_out = rows[i]['o'], rows[i]['c']
        else:                                            # overnight (mismo que backtest)
            if i >= n - 1 or not gate(i):
                continue
            px_in, px_out = rows[i]['c'], rows[i + 1]['o']
        r = _net_leg(px_out, px_in, comm)
        trades.append(r)
        eq *= (1 + r)
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak * 100)
    wins = sum(1 for r in trades if r > 0)
    return dict(n=len(trades), wr=round(100.0 * wins / len(trades), 1) if trades else None,
                net=(eq - 1) * 100, dd=dd, cost_pct=round(100 * 2 * comm * len(trades), 2))


def backtest_span(rows, enter_i, exit_i, comm=COMMISSION):
    """Posicion continua entre el open de 'enter' y el close de 'exit' (calendario)."""
    eq = peak = 1.0
    dd = 0.0
    trades = []
    cur_in = None
    for i, r in enumerate(rows):
        wd = weekday(r['date'])
        if cur_in is None and wd == enter_i:
            cur_in = (i, r['o'])
        elif cur_in is not None and wd == exit_i:
            trades.append(_net_leg(r['c'], cur_in[1], comm))
            eq *= 1 + trades[-1]
            peak = max(peak, eq)
            dd = max(dd, (peak - eq) / peak * 100)
            cur_in = None
    if cur_in is not None:                                # posicion abierta al final
        trades.append(_net_leg(rows[-1]['c'], cur_in[1], comm))
        eq *= 1 + trades[-1]
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak * 100)
    wins = sum(1 for t in trades if t > 0)
    return dict(n=len(trades), wr=round(100.0 * wins / len(trades), 1) if trades else None,
                net=(eq - 1) * 100, dd=dd, cost_pct=round(100 * 2 * comm * len(trades), 2))


# ---------------- gates (solo usan informacion hasta el cierre i) ----------------

class Ind:
    def __init__(self, rows):
        self.c = [r['c'] for r in rows]
        self.sma50 = sma(self.c, 50)
        self.sma200 = sma(self.c, 200)
        self.rsi14 = rsi(self.c, 14)


def make_gates(ind):
    """Devuelve dict nombre -> gate(i) para un simbolo dado."""
    c, s50, s200, r14 = ind.c, ind.sma50, ind.sma200, ind.rsi14

    def yes(i):
        return True

    def above50(i):
        return s50[i] is not None and c[i] > s50[i]

    def above200(i):
        return s200[i] is not None and c[i] > s200[i]

    def sma_cross(i):
        return s50[i] is not None and s200[i] is not None and s50[i] > s200[i]

    def above200_rsi(i):
        return (s200[i] is not None and c[i] > s200[i]
                and r14[i] is not None and r14[i] > 50)

    def dip(i):
        return i >= 1 and c[i] < c[i - 1]

    def dip_200(i):
        return i >= 1 and c[i] < c[i - 1] and s200[i] is not None and c[i] > s200[i]

    return {'always': yes, 'above50': above50, 'above200': above200,
            'sma50gt200': sma_cross, 'above200_rsi50': above200_rsi,
            'dip': dip, 'dip_above200': dip_200}


# ---------------- ejecucion por variante ----------------

def run_variant(name, rows_map, kind='overnight', gate_key=None, comm=COMMISSION,
                max_gap=99, span=None):
    per = {}
    for sym, rows in rows_map.items():
        ind = Ind(rows)
        if kind == 'span':
            res = backtest_span(rows, span[0], span[1], comm)
        elif kind == 'intraday':
            res = backtest_leg(rows, 'intraday', comm=comm)
        else:
            res = backtest(rows, make_gates(ind)[gate_key], comm=comm, max_gap=max_gap)
        per[sym] = res
    geo = 1.0
    for s in SYMS:
        geo *= (1 + per[s]['net'] / 100.0)
    geo = (geo ** (1.0 / len(SYMS)) - 1) * 100
    return dict(name=name, kind=kind, gate=gate_key, per_sym=per, net_geo=geo,
                dd_worst=max(per[s]['dd'] for s in SYMS),
                n_total=sum(per[s]['n'] for s in SYMS))


def bh(rows_map):
    """Buy&hold desde la fila 200 (mismo warmup que las variantes) con su DD."""
    out = {}
    geo = 1.0
    for s, rows in rows_map.items():
        base = rows[200]['c']
        r = (rows[-1]['c'] / base - 1) * 100
        eq = peak = 1.0
        dd = 0.0
        prev = base
        for x in rows[201:]:
            eq *= x['c'] / prev
            prev = x['c']
            peak = max(peak, eq)
            dd = max(dd, (peak - eq) / peak * 100)
        out[s] = dict(net=r, dd=dd)
        geo *= (1 + r / 100.0)
    return dict(per_sym=out, net_geo=(geo ** (1.0 / len(SYMS)) - 1) * 100,
                dd_worst=max(v['dd'] for v in out.values()))


# ---------------- reporte ----------------

def row_line(label, res):
    p = res['per_sym']
    cells = " ".join(f"{s} {p[s]['net']:+8.0f}%/{p[s]['dd']:4.1f}" for s in SYMS)
    return (f"{label:26s} n={res['n_total']:5d} net_geo {res['net_geo']:+9.1f}% "
            f"DDmax {res['dd_worst']:5.1f}% | {cells}")


def main():
    data = load_universe(SYMS)
    out = {'meta': dict(commission=COMMISSION, split_year=SPLIT, syms=list(SYMS),
                        rows={s: len(data[s]) for s in SYMS},
                        first=data['SPY'][0]['date'], last=data['SPY'][-1]['date'])}

    print(f"datos {out['meta']['first']} -> {out['meta']['last']}  "
          f"filas SPY={len(data['SPY'])}  comision={COMMISSION*100:.2f}%/lado\n")

    # --- T0: descomposicion de referencia (sin comision) ---
    print("== T0. Descompensacion bruta close->open vs open->close (sin comision, desde fila 200) ==")
    t0 = {}
    for s in SYMS:
        rows = data[s]
        on = idl = ctc = 1.0
        for i in range(200, len(rows)):
            on *= rows[i]['o'] / rows[i - 1]['c']
            idl *= rows[i]['c'] / rows[i]['o']
        for i in range(201, len(rows)):
            ctc *= rows[i]['c'] / rows[i - 1]['c']
        t0[s] = dict(overnight=(on - 1) * 100, intraday=(idl - 1) * 100, ctc=(ctc - 1) * 100)
        print(f"  {s}: overnight {(on-1)*100:+9.0f}% | intradia {(idl-1)*100:+8.0f}% "
              f"| close-to-close {(ctc-1)*100:+8.0f}%")
    out['t0_decomposition'] = t0

    # --- T1: naive, todas las noches ---
    print("\n== T1. Overnight NAIVE (comprar cierre i, vender open i+1, TODAS las noches) ==")
    naive = run_variant('naive_all_nights', data, 'overnight', 'always')
    for s in SYMS:
        p = naive['per_sym'][s]
        print(f"  {s}: n={p['n']:5d} wr {p['wr']}% bruto {p['gross']:+9.0f}% "
              f"neto {p['net']:+8.0f}% DD {p['dd']:4.1f}% | comision pagada ~{2*COMMISSION*p['n']*100:.0f}% del notional")
    print(row_line('T1 naive', naive))
    out['t1_naive'] = naive

    # --- T2: filtros de regimen ---
    print("\n== T2. Overnight con filtro de regimen (en el cierre i) ==")
    t2 = {}
    for gk in ('above50', 'above200', 'sma50gt200', 'above200_rsi50'):
        r = run_variant('regime_' + gk, data, 'overnight', gk)
        t2[gk] = r
        print(row_line(f"T2 {gk}", r))
    out['t2_regime'] = t2

    # --- T3: dip overnight ---
    print("\n== T3. Dip overnight (cierre_i < cierre_{i-1}) ==")
    t3 = {}
    for gk in ('dip', 'dip_above200'):
        r = run_variant('dip_' + gk, data, 'overnight', gk)
        t3[gk] = r
        print(row_line(f"T3 {gk}", r))
    out['t3_dip'] = t3

    # --- T4: variantes de finde / calendario ---
    print("\n== T4. Calendario ==")
    mon_fri = run_variant('span_mon_open_to_fri_close', data, 'span', span=(0, 4))
    print(row_line("T4a lun-open->vie-close", mon_fri))
    weekday_nights = {}
    for s in SYMS:
        rows = data[s]
        ind = Ind(rows)
        # noches "de finde" = las que empiezan en cierre de miercoles? No: la noche
        # i->i+1 es de finde si el dia i es viernes (viernes-cierre -> lunes-open).
        def gate(i, rows=rows):
            return weekday(rows[i]['date']) != 4
        r = backtest(rows, gate)
        weekday_nights[s] = r
    geo = 1.0
    for s in SYMS:
        geo *= (1 + weekday_nights[s]['net'] / 100.0)
    wk = dict(name='nights_excl_weekend', kind='overnight', gate='not_friday',
              per_sym=weekday_nights, net_geo=(geo ** 0.25 - 1) * 100,
              dd_worst=max(weekday_nights[s]['dd'] for s in SYMS),
              n_total=sum(weekday_nights[s]['n'] for s in SYMS))
    print(row_line("T4b todas noches menos finde", wk))
    # extra: solo la noche de finde (viernes-cierre -> lunes-open) para aislar el efecto
    only_fri = {}
    for s in SYMS:
        rows = data[s]
        only_fri[s] = backtest(rows, lambda i, rows=rows: weekday(rows[i]['date']) == 4)
    geo = 1.0
    for s in SYMS:
        geo *= (1 + only_fri[s]['net'] / 100.0)
    frin = dict(name='weekend_night_only', kind='overnight', gate='friday_only', per_sym=only_fri,
                net_geo=(geo ** 0.25 - 1) * 100, dd_worst=max(only_fri[s]['dd'] for s in SYMS),
                n_total=sum(only_fri[s]['n'] for s in SYMS))
    print(row_line("T4c solo noche finde (vie->lun)", frin))
    out['t4_calendar'] = dict(mon_to_fri=mon_fri, nights_excl_weekend=wk, weekend_night_only=frin)

    # --- T5: piernas complementarias ---
    print("\n== T5. Pierna complementaria (plano de noche, largo open->close con comision) ==")
    intra = run_variant('intraday_all_days', data, 'intraday')
    for s in SYMS:
        p = intra['per_sym'][s]
        print(f"  {s}: n={p['n']:5d} wr {p['wr']}% neto {p['net']:+8.0f}% DD {p['dd']:4.1f}% "
              f"| comision pagada ~{2*COMMISSION*p['n']*100:.0f}%")
    print(row_line('T5 intraday (flat overnight)', intra))
    # piernas de las variantes con filtro: quien aporta el retorno
    split_legs = {}
    for gk in ('above200', 'dip_above200'):
        on = run_variant('on_' + gk, data, 'overnight', gk)
        idl = {}
        for s in SYMS:
            rows = data[s]
            ind = Ind(rows)
            gt = make_gates(ind)[gk]
            # intraday del dia i+1 para las noches que se mantuvieron
            eq = peak = 1.0
            dd = 0.0
            tr = []
            for i in range(200, len(rows) - 1):
                if not gt(i):
                    continue
                r_ = _net_leg(rows[i + 1]['c'], rows[i + 1]['o'], COMMISSION)
                tr.append(r_)
                eq *= (1 + r_)
                peak = max(peak, eq)
                dd = max(dd, (peak - eq) / peak * 100)
            idl[s] = dict(n=len(tr), wr=round(100.0 * sum(1 for x in tr if x > 0) / len(tr), 1) if tr else None,
                          net=(eq - 1) * 100, dd=dd, gross=None, cost_pct=round(200 * COMMISSION * len(tr), 2))
        geo = 1.0
        for s in SYMS:
            geo *= (1 + idl[s]['net'] / 100.0)
        leg = dict(name='intraday_after_' + gk, per_sym=idl, net_geo=(geo ** 0.25 - 1) * 100,
                   dd_worst=max(idl[s]['dd'] for s in SYMS), n_total=sum(idl[s]['n'] for s in SYMS))
        split_legs[gk] = dict(overnight=on['net_geo'], intraday_next_day=leg)
        print(f"  {gk}: overnight net_geo {on['net_geo']:+8.1f}% | "
              f"intradia del dia siguiente (mismo set de dias) net_geo {leg['net_geo']:+8.1f}% DDmax {leg['dd_worst']:.1f}")
    out['t5_legs'] = dict(intraday_all=intra, filtered=split_legs)

    # --- T6: IS/OOS de las 3 mejores variantes de T2-T4 ---
    print("\n== T6. Split IS(<2016)/OOS(>=2016) por anio ==")
    d_is = {s: [r for r in data[s] if int(r['date'][:4]) < SPLIT] for s in SYMS}
    d_oos = {s: [r for r in data[s] if int(r['date'][:4]) >= SPLIT] for s in SYMS}

    # ranking full-period de candidatos T2-T4 para elegir top3 por net_geo con DD razonable
    cands = {}
    for gk in ('above50', 'above200', 'sma50gt200', 'above200_rsi50'):
        cands['regime_' + gk] = t2[gk]
    for gk in ('dip', 'dip_above200'):
        cands['dip_' + gk] = t3[gk]
    cands['cal_mon_fri'] = mon_fri
    cands['cal_nights_no_weekend'] = wk
    ranked = sorted(cands.items(), key=lambda kv: -kv[1]['net_geo'])
    print("  ranking full-period candidatos T2-T4 (net_geo / DDmax):")
    for nm, r in ranked:
        print(f"    {nm:26s} {r['net_geo']:+9.1f}%  DD {r['dd_worst']:5.1f}%  n {r['n_total']}")

    top3 = [nm for nm, _ in ranked[:3]]
    # variantes de calendario no tienen gate: mapeo a como re-ejecutarlas
    def run_named(nm, dm):
        if nm.startswith('regime_'):
            return run_variant(nm, dm, 'overnight', nm[len('regime_'):])
        if nm in ('dip_dip', 'dip_dip_above200'):
            return run_variant(nm, dm, 'overnight', nm[len('dip_'):])
        if nm == 'cal_mon_fri':
            return run_variant(nm, dm, 'span', span=(0, 4))
        if nm == 'cal_nights_no_weekend':
            per = {}
            for s in SYMS:
                rows = dm[s]
                per[s] = backtest(rows, lambda i, rows=rows: weekday(rows[i]['date']) != 4)
            geo = 1.0
            for s in SYMS:
                geo *= (1 + per[s]['net'] / 100.0)
            return dict(name=nm, kind='overnight', gate='not_friday', per_sym=per,
                        net_geo=(geo ** 0.25 - 1) * 100,
                        dd_worst=max(per[s]['dd'] for s in SYMS),
                        n_total=sum(per[s]['n'] for s in SYMS))
        raise KeyError(nm)

    t6 = {}
    print("\n  variante                 | IS net_geo   DDmax | OOS net_geo  DDmax")
    for nm in top3:
        a = run_named(nm, d_is)
        b = run_named(nm, d_oos)
        t6[nm] = dict(IS=a, OOS=b)
        print(f"    {nm:24s} | {a['net_geo']:+9.1f}% {a['dd_worst']:6.1f}% | "
              f"{b['net_geo']:+9.1f}% {b['dd_worst']:6.1f}%")

    bh_is, bh_oos = bh(d_is), bh(d_oos)
    print(f"\n  B&H IS net_geo {bh_is['net_geo']:+8.1f}% DDmax {bh_is['dd_worst']:.1f}"
          f" | OOS net_geo {bh_oos['net_geo']:+8.1f}% DDmax {bh_oos['dd_worst']:.1f}")
    print(f"  B&H SPY: IS {bh_is['per_sym']['SPY']['net']:+.0f}% (DD {bh_is['per_sym']['SPY']['dd']:.1f}) | "
          f"OOS {bh_oos['per_sym']['SPY']['net']:+.0f}% (DD {bh_oos['per_sym']['SPY']['dd']:.1f})")
    out['t6_isoos'] = t6
    out['benchmark_bh'] = dict(IS=bh_is, OOS=bh_oos)

    # --- T7 extra: sensibilidad a huecos largos (noches festivas multi-dia) ---
    print("\n== T7. Sensibilidad: excluir noches con hueco >3 dias calendario (festivos largos) ==")
    t7 = {}
    for nm in top3 + ['naive_all_nights']:
        if nm == 'naive_all_nights':
            gk = 'always'
        elif nm.startswith('regime_'):
            gk = nm[len('regime_'):]
        elif nm in ('dip_dip', 'dip_dip_above200'):
            gk = nm[len('dip_'):]
        else:
            continue
        r = run_variant(nm + '_nogap', data, 'overnight', gk, max_gap=3)
        t7[nm] = r
        print(row_line(f"T7 {nm} (gap<=3d)", r))
    out['t7_nogap'] = t7

    # --- T8: comision de equilibrio + control de baja rotacion ---
    print("\n== T8. Comision de equilibrio (por lado) para que cada variante quede en 0 neto ==")
    be = {}
    for nm, gk in (('naive_all_nights', 'always'), ('regime_above200', 'above200'),
                   ('dip_dip_above200', 'dip_above200'), ('cal_nights_no_weekend', None)):
        if gk is None:
            continue
        lo, hi = 0.0, 0.05
        for _ in range(60):
            mid = (lo + hi) / 2
            r = run_variant('be', data, 'overnight', gk, comm=mid)
            if r['net_geo'] > 0:
                lo = mid
            else:
                hi = mid
        be[nm] = dict(comm_breakeven_pct=round(lo * 100, 4))
        print(f"    {nm:26s} breakeven comision/lado = {lo*100:.3f}% "
              f"(pagamos {COMMISSION*100:.2f}%)")
    # control de baja rotacion: 4 cierres caidos, mantener 5 dias (comparable al lider del leaderboard)
    print("\n== T8b. Control de BAJA rotacion con la misma tesis (4 cierres caidos -> mantener 5 dias) ==")
    low = {}
    for s in SYMS:
        rows = data[s]
        c = [r['c'] for r in rows]
        eq = peak = 1.0
        dd = 0.0
        tr = []
        i = 250
        while i < len(rows) - 6:
            if all(c[i - j] < c[i - j - 1] for j in range(4)):
                r_ = _net_leg(rows[i + 5]['c'], rows[i]['c'], COMMISSION)
                tr.append(r_)
                eq *= (1 + r_)
                peak = max(peak, eq)
                dd = max(dd, (peak - eq) / peak * 100)
                i += 6
            else:
                i += 1
        low[s] = dict(n=len(tr), wr=round(100.0 * sum(1 for x in tr if x > 0) / len(tr), 1),
                      net=(eq - 1) * 100, dd=dd, gross=None, cost_pct=round(200 * COMMISSION * len(tr), 2))
    geo = 1.0
    for s in SYMS:
        geo *= (1 + low[s]['net'] / 100.0)
    ctrl = dict(name='low_turnover_4down_hold5', per_sym=low, net_geo=(geo ** 0.25 - 1) * 100,
                dd_worst=max(low[s]['dd'] for s in SYMS), n_total=sum(low[s]['n'] for s in SYMS))
    print(row_line('T8b 4down hold5', ctrl))
    ctrl_is, ctrl_oos = {}, {}
    for tag, dm, dest in (('IS', d_is, ctrl_is), ('OOS', d_oos, ctrl_oos)):
        per = {}
        for s in SYMS:
            rows = dm[s]
            c = [r['c'] for r in rows]
            eq = peak = 1.0
            dd = 0.0
            tr = []
            i = 250
            while i < len(rows) - 6:
                if all(c[i - j] < c[i - j - 1] for j in range(4)):
                    r_ = _net_leg(rows[i + 5]['c'], rows[i]['c'], COMMISSION)
                    tr.append(r_)
                    eq *= (1 + r_)
                    peak = max(peak, eq)
                    dd = max(dd, (peak - eq) / peak * 100)
                    i += 6
                else:
                    i += 1
            per[s] = dict(n=len(tr), net=(eq - 1) * 100, dd=dd)
        geo = 1.0
        for s in SYMS:
            geo *= (1 + per[s]['net'] / 100.0)
        dest.update(per_sym=per, net_geo=(geo ** 0.25 - 1) * 100,
                    dd_worst=max(per[s]['dd'] for s in SYMS))
        print(f"    control T8b {tag}: net_geo {dest['net_geo']:+7.1f}% DDmax {dest['dd_worst']:5.1f}%"
              f" | " + " ".join(f"{s} {per[s]['net']:+6.0f}%/{per[s]['dd']:4.1f}" for s in SYMS))

    # split IS/OOS del control de calendario (lun-open -> vie-close) por simbolo
    mf = {}
    for tag, dm in (('IS', d_is), ('OOS', d_oos)):
        per = {s: backtest_span(dm[s], 0, 4, COMMISSION) for s in SYMS}
        geo = 1.0
        for s in SYMS:
            geo *= (1 + per[s]['net'] / 100.0)
        mf[tag] = dict(per_sym=per, net_geo=(geo ** 0.25 - 1) * 100,
                       dd_worst=max(per[s]['dd'] for s in SYMS))

    out['t8_breakeven'] = be
    out['t8b_low_turnover_control'] = ctrl
    out['t8b_control_isoos'] = dict(IS=ctrl_is, OOS=ctrl_oos)
    out['t4_mon_fri_isoos'] = mf

    os.makedirs(CACHE, exist_ok=True)
    with open(OUT, 'w') as f:
        json.dump(out, f, indent=1)
    print(f"\nJSON -> {OUT}")


if __name__ == '__main__':
    main()
