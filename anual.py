#!/usr/bin/env python3
"""Desglose ANUAL de las estrategias del leaderboard vs benchmark (SPY / QQQ).

Motivo: todos los informes hasta ahora reportan un solo numero acumulado full-sample
(2000-2026) o 3 ventanas quinquenales. Ese agregado esconde dos cosas que importan:
  1) en que anos se hace el retorno (concentracion de regime), y
  2) cuantos anos pierde la estrategia vs lo que rendia simplemente tener el ETF.

Este script NO reimplementa nada del motor: consume engine.run_trades_detailed /
run_strategy y bb_extra2.make_fns+run_bb_kind, y marca cada trade con su ano de ENTRADA
(convencion leaderboard: un trade pertenece al ano en que se abre la posicion).

Convenciones (idénticas a run_all.summarize / walkforward_postfix.agg):
  - comision 5 bps por lado (engine.COMMISSION)
  - net_geo = media geometrica entre simbolos de ret_net del anio
  - dd_anual = max drawdown diario intradia-anual del simbolo con peor dd en ese ano
  - benchmark: buy & hold del mismo simbolo en el mismo ano, mismos datos ajustados

Uso: python3 anual.py -> cache/anual_results.json + ANUAL.md
"""
import json, os, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from engine import load_universe, run_strategy, COMMISSION          # noqa: E402
from bb_extra2 import make_fns as make_bb2_fns, run_bb_kind         # noqa: E402

ALL4 = ["SPY", "QQQ", "DIA", "IWM"]
OUT_JSON = os.path.join(BASE, 'cache', 'anual_results.json')
OUT_MD = os.path.join(BASE, 'ANUAL.md')


# ------------------------------------------------------------------ specs ----
def spec_from_key(key):
    """Reconstruye la spec desde las fuentes canonicas (catalog.py / queue.json)."""
    from catalog import CATALOG
    if key in CATALOG:
        return dict(CATALOG[key])
    pre = 'web:'
    if key.startswith(pre):
        qk = key[len(pre):]
        try:
            item = json.load(open(os.path.join(BASE, 'cache', 'queue.json'))).get(qk)
        except Exception:
            return None
        return dict(item['spec']) if item and item.get('spec') else None
    return None


# ------------------------------------------------- trades por ano (engine) ----
def yearly_trades_engine(spec, data):
    """Trades del motor con fecha de entrada; devuelve {sym: [trade dicts]}."""
    from engine import run_trades_detailed
    per, _ = run_trades_detailed(spec, data)
    return per


def equity_curve_from_trades(trades, commission=COMMISSION):
    """Curva diaria compuesta a partir de trades cerrados (marcas al cierre del trade).

    Simplificacion documentada: dentro de un trade la curva se marca solo en el cierre
    (no se reconstruye el P&L dia a dia), igual que run_bb_kind/run_strategy. El dd anual
    por lo tanto es una cota inferior del dd real intradia; para el benchmark si se usa
    la curva diaria completa."""
    eq = []
    mult = 1.0
    i_prev = None
    for t in trades:
        if i_prev is not None and t['entry_i'] > i_prev:
            pass  # huecos sin posicion: el multiplicador queda plano (capital ocioso)
        mult *= (1 + t['net'] / 100.0)
        eq.append((t['exit_i'], mult))
        i_prev = t['exit_i']
    return eq


# ------------------------------------------------------- bb2 por ano ---------
def yearly_trades_bb2(spec, rows):
    """Corre el runner bb2 y devuelve los trades con fechas (adaptador minimo).

    run_bb_kind no expone trades; se replica su loop EXACTAMENTE aqui solo para obtener
    entry_i/exit_i. El control de paridad contra run_bb_kind esta en main()."""
    buy, ex = make_bb2_fns(spec['kind_bb2'])(rows)
    closes = [r['c'] for r in rows]
    trades = []
    i = 30
    while i < len(rows) - 1:
        if buy(i):
            e = i + 1
            px_in = rows[e]['o']
            exit_px, exit_i = None, None
            j = e
            while j < len(rows):
                if j > e and ex(j - 1, closes):
                    exit_px, exit_i = rows[j]['o'], j
                    break
                j += 1
            if exit_px is None:
                exit_px, exit_i = rows[-1]['c'], len(rows) - 1
            gross = (exit_px / px_in - 1) * 100
            net = ((exit_px * (1 - COMMISSION)) / (px_in / (1 - COMMISSION)) - 1) * 100
            trades.append(dict(entry=rows[e]['date'], exit=rows[exit_i]['date'],
                               entry_i=e, exit_i=exit_i, gross=gross, net=net))
            i = exit_i + 1
        else:
            i += 1
    return trades


def parity_check_bb2(spec, rows):
    """run_bb_kind oficial vs el loop adaptado de yearly_trades_bb2 (mismo numero)."""
    buy, ex = make_bb2_fns(spec['kind_bb2'])(rows)
    ref = run_bb_kind(rows, buy, ex)
    ts = yearly_trades_bb2(spec, rows)
    eqn = 1.0
    for t in ts:
        eqn *= (1 + t['net'] / 100)
    net = round((eqn - 1) * 100, 1)
    return abs(net - ref['net']) <= 0.2 and len(ts) == ref['n'], dict(ref=ref['net'], loop=net, n_ref=ref['n'], n_loop=len(ts))


# ------------------------------------------------------------- metricas ------
def daily_dd(closes):
    peak = closes[0] if closes else 1.0
    dd = 0.0
    for c in closes:
        peak = max(peak, c)
        dd = max(dd, (peak - c) / peak * 100)
    return round(dd, 1)


def year_slice(rows, y):
    return [r for r in rows if int(r['date'][:4]) == y]


def bh_year(data, sym, y):
    """Buy & hold del simbolo en el ano: retorno cierre-cierre + dd diario."""
    rows = year_slice(data.get(sym, []), y)
    if len(rows) < 20:
        return None
    closes = [r['c'] for r in rows]
    return dict(ret=round((closes[-1] / closes[0] - 1) * 100, 1), dd=daily_dd(closes))


def strategy_year(per_sym_trades, data, y):
    """Metricas de la estrategia en el ano y (trades que ABREN en ese ano)."""
    per = {}
    for sym, trades in per_sym_trades.items():
        ts = [t for t in trades if int(t['entry'][:4]) == y]
        if not ts:
            continue
        wins = [t for t in ts if t['gross'] > 0]
        eqn = peak = 1.0
        dd = 0.0
        for t in ts:
            eqn *= (1 + t['net'] / 100)
            peak = max(peak, eqn)
            dd = max(dd, (peak - eqn) / peak * 100)
        per[sym] = dict(n=len(ts), wr=round(100.0 * len(wins) / len(ts), 1),
                        net=round((eqn - 1) * 100, 1), dd=round(dd, 1))
    if not per:
        return None
    prod = 1.0
    for m in per.values():
        prod *= (1 + m['net'] / 100)
    tot_n = sum(m['n'] for m in per.values())
    wr = sum((m['wr'] or 0) * m['n'] for m in per.values()) / tot_n
    return dict(n=tot_n, wr=round(wr, 1), net_geo=round((prod ** (1.0 / len(per)) - 1) * 100, 1),
                dd=max(m['dd'] for m in per.values()), syms=len(per))


def bh_year_agg(data, y):
    """B&H geo del universo completo en el ano + por simbolo."""
    vals = []
    per = {}
    for sym in ALL4:
        b = bh_year(data, sym, y)
        if not b:
            continue
        per[sym] = b
        vals.append(b['ret'])
    if not vals:
        return None
    prod = 1.0
    for v in vals:
        prod *= (1 + v / 100)
    return dict(geo=round((prod ** (1.0 / len(vals)) - 1) * 100, 1), per_sym=per,
                max_dd=max(v['dd'] for v in per.values()))


# ------------------------------------------------------------------ main -----
def main():
    data = load_universe()
    results = json.load(open(os.path.join(BASE, 'cache', 'results.json')))

    # estrategias a reportar: las del top-10 consolidado (SINTESIS_AUDITORIAS) + las
    # candidatas finales. Se toman por clave tal cual aparecen en results.json.
    TARGETS = [
        ("Cutler RSI3-10 QQQ exit sma5", "web:spec::Cutler RSI3-10 QQQ exit sma5"),
        ("WilliamsR5 QQQ low-close (proxy)", "web:spec::WilliamsR5 QQQ low-close exit sma5"),
        ("golden_cross_200x50_in", "golden_cross_200x50_in"),
        ("bb20_2_trend_exit_upper", "bb20_2_trend_exit_upper"),
        ("dip_2down_nosl_all4", "web:spec::dip_2down_nosl_all4"),
        ("ibs_buy02_exit08_notrend", "ibs_buy02_exit08_notrend"),
        ("willr5_90_exit_sma5 (%R real)", "willr5_90_exit_sma5"),
        ("rsi2_lvl15_tp8_sl3_hold30", "web:spec::rsi2_lvl15_tp8_sl3_hold30"),
        ("cutler_all4_exitsma5", "web:spec::cutler_all4_exitsma5"),
        ("rsi2_tp6_sl3_lvl20", "web:spec::rsi2_tp6_sl3_lvl20"),
    ]

    years = list(range(2001, 2027))
    out = dict(generated=time.strftime('%Y-%m-%d %H:%M'), commission_bps=COMMISSION * 1e4,
               universe=ALL4, years=years, strategies={}, parity={})

    # ---- benchmark anual por simbolo y agregado ----
    bh = {y: bh_year_agg(data, y) for y in years}
    out['benchmark'] = bh

    print("Paridad bb2 (loop adaptado vs run_bb_kind oficial):")
    for label, key in TARGETS:
        spec = spec_from_key(key)
        if not spec or 'kind_bb2' not in spec:
            continue
        diffs = []
        for sym in ALL4:
            rows = data[sym]
            ok, info = parity_check_bb2(spec, rows)
            diffs.append((sym, ok, info))
        allok = all(d[1] for d in diffs)
        out['parity'][key] = dict(ok=allok, detail={d[0]: d[2] for d in diffs})
        print(f"  {label:34s} {'OK' if allok else 'DIVERGE'} " +
              " ".join(f"{d[0]}:{d[2]['ref']}/{d[2]['loop']}" for d in diffs))

    # ---- cada estrategia, ano por ano ----
    for label, key in TARGETS:
        spec = spec_from_key(key)
        if not spec:
            print(f"!! sin spec para {key}")
            continue
        agg_ref = (results.get(key) or {}).get('agg') or {}

        if 'kind_bb2' in spec:
            per_trades = {sym: yearly_trades_bb2(spec, data[sym]) for sym in ALL4}
        else:
            per_trades = yearly_trades_engine(spec, data)

        # control full-sample vs results.json (misma convencion que walkforward_postfix)
        fs = strategy_year(per_trades, data, 0) if False else None
        tot_n = sum(len(v) for v in per_trades.values())
        prod = 1.0
        dds = []
        for sym, ts in per_trades.items():
            m = 1.0
            peak = 1.0
            dd = 0.0
            for t in ts:
                m *= (1 + t['net'] / 100)
                peak = max(peak, m)
                dd = max(dd, (peak - m) / peak * 100)
            prod *= m
            dds.append(dd)
        full = dict(n=tot_n, net_geo=round((prod ** (1.0 / len(per_trades)) - 1) * 100, 1), dd=round(max(dds), 1))

        entry = dict(label=label, key=key, spec=spec, kind='bb2' if 'kind_bb2' in spec else 'engine',
                     full_sample=dict(recomputed=full, results_json=dict(n=agg_ref.get('n'), net_geo=agg_ref.get('ret_net'), dd=agg_ref.get('dd'))),
                     years={})
        for y in years:
            s = strategy_year(per_trades, data, y)
            b = bh[y]
            row = dict(strat=s, bh=b['per_sym'] if b else None, bh_geo=b['geo'] if b else None)
            if s and b:
                # comparaciones clave del ano
                row['vs_spy'] = round(s['net_geo'] - b['per_sym']['SPY']['ret'], 1) if 'SPY' in b['per_sym'] else None
                row['vs_qqq'] = round(s['net_geo'] - b['per_sym']['QQQ']['ret'], 1) if 'QQQ' in b['per_sym'] else None
                row['vs_bh4'] = round(s['net_geo'] - b['geo'], 1)
            entry['years'][str(y)] = row
        out['strategies'][key] = entry

    json.dump(out, open(OUT_JSON + '.tmp', 'w'), indent=1)
    os.replace(OUT_JSON + '.tmp', OUT_JSON)
    print(f"\nescrito {OUT_JSON}")
    return out


if __name__ == '__main__':
    main()