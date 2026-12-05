#!/usr/bin/env python3
"""Auditoria de DEPENDENCIA entre las top-5 post-fix (subagente risk quant).

Mide si el top-5 del leaderboard aporta diversificacion real o son la misma apuesta:
  1) VALIDA cada dato: reconstruye n/wr/ret_net/dd de cada estrategia con engine.run_trades_detailed
     (+ replica expuesta del runner bb2 para bb20_2_trend_exit_upper) y compara contra el bundle
     cache/audit_bundles_v2/loteD_top5_corr.json. Nada se confia sin reproduccion exacta.
  2) Series de retornos DIARIOS mark-to-market (misma convencion que analyze_temporal.py §4a:
     dia de entrada open->close, dias intermedios close->close, dia de salida close anterior->open;
     cartera eq-peso entre simbolos con cash en plano). Matriz de correlacion pairwise.
  3) Solapamiento de posiciones simultaneas (% dias con posicion en >=2 estrategias).
  4) Pares redundantes (rho > 0.7), veredicto de diversificacion y recomendacion de descarte.

Uso: python3 analyze_corr_top5.py
"""
import json, os, sys, math, itertools
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_trades_detailed, COMMISSION  # fuente unica del loop
from catalog import CATALOG
from bb_extra2 import make_fns as mk2

BASE = os.path.dirname(os.path.abspath(__file__))
BUNDLE = os.path.join(BASE, 'cache', 'audit_bundles_v2', 'loteD_top5_corr.json')
QUEUE = os.path.join(BASE, 'cache', 'queue.json')

# ------------------------------------------------------------------ specs de las top-5 ----
q = json.load(open(QUEUE))
SPECS = {
    'cutler':  q['spec::Cutler RSI3-10 QQQ exit sma5']['spec'],
    'willr5':  q['spec::WilliamsR5 QQQ low-close exit sma5']['spec'],
    'golden':  CATALOG['golden_cross_200x50_in'],
    'dip2':    q['spec::dip_2down_nosl_all4']['spec'],
}
BB_SPEC = CATALOG['bb20_2_trend_exit_upper']          # kind_bb2 -> runner bb_extra2
KEY_BUNDLE = {
    'cutler': 'web:spec::Cutler RSI3-10 QQQ exit sma5',
    'willr5': 'web:spec::WilliamsR5 QQQ low-close exit sma5',
    'golden': 'golden_cross_200x50_in',
    'bb2':    'bb20_2_trend_exit_upper',
    'dip2':   'web:spec::dip_2down_nosl_all4',
}
NAMES = {
    'cutler': 'Cutler RSI3-10 QQQ exit sma5',
    'willr5': 'WilliamsR5 QQQ low-close exit sma5 (proxy lowest_close)',
    'golden': 'golden_cross_200x50_in',
    'bb2':    'bb20_2_trend_exit_upper',
    'dip2':   'dip_2down_nosl_all4',
}


def run_bb_exposed(rows, buy_fn, exit_fn, commission=COMMISSION):
    """Replica EXACTA de bb_extra2.run_bb_kind (mismo loop) pero exponiendo fechas/indices.
    Senal en cierre i -> entrada open i+1; salida cuando exit_fn(j-1) es True -> open j."""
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
                if j > e and exit_fn(j - 1, closes):
                    exit_px, exit_i = rows[j]['o'], j
                    break
                j += 1
            if exit_px is None:
                exit_px, exit_i = rows[-1]['c'], len(rows) - 1
            gross = (exit_px / px_in - 1) * 100
            net = ((exit_px * (1 - commission)) / (px_in / (1 - commission)) - 1) * 100
            trades.append(dict(entry=rows[e]['date'], exit=rows[exit_i]['date'], reason='EXIT',
                               entry_i=e, exit_i=exit_i, px_in=px_in, px_out=exit_px,
                               gross=gross, net=net))
            i = exit_i + 1
        else:
            i += 1
    return trades


def collect_trades(data):
    """trades[sym] por estrategia, con fechas e indices exactos del motor."""
    out = {}
    for key in ('cutler', 'willr5', 'golden', 'dip2'):
        per, _ = run_trades_detailed(SPECS[key], data)
        out[key] = per
    # bb2: runner bb_extra2 sobre los 4 ETFs (igual que run_all.py rama kind_bb2)
    build = mk2(BB_SPEC['kind_bb2'])
    out['bb2'] = {sym: run_bb_exposed(data[sym], *build(data[sym])) for sym in ('SPY', 'QQQ', 'DIA', 'IWM')}
    return out


def agg_from_trades(trades_by_sym):
    """Agregado con la convencion de run_all.summarize(): geo por simbolo, wr ponderado, dd max."""
    tot_n = sum(len(t) for t in trades_by_sym.values())
    if not tot_n:
        return None
    wins = sum(1 for ts in trades_by_sym.values() for t in ts if t['gross'] > 0)
    prod_g = prod_n = 1.0
    dds = []
    for ts in trades_by_sym.values():
        eqg = eqn = peak = 1.0
        dd = 0.0
        for t in ts:
            eqg *= (1 + t['gross'] / 100)
            eqn *= (1 + t['net'] / 100)
            peak = max(peak, eqn)
            dd = max(dd, (peak - eqn) / peak * 100)
        prod_g *= eqg
        prod_n *= eqn
        dds.append(dd)
    nsym = len(trades_by_sym)
    return dict(n=tot_n, wr=round(100.0 * wins / tot_n, 1),
                ret_gross=round((prod_g ** (1 / nsym) - 1) * 100, 1),
                ret_net=round((prod_n ** (1 / nsym) - 1) * 100, 1),
                dd=round(max(dds), 1))


def pearson(x, y):
    n = len(x)
    if n < 3:
        return float('nan')
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return sxy / (sx * sy) if sx and sy else float('nan')


def daily_mtm(trades_by_sym, data):
    """Retorno diario mark-to-market de la estrategia (cartera eq-peso entre simbolos).
    Convencion IDENTICA a analyze_temporal.daily_series (§4a del top-5 viejo):
      dia de entrada i0: open[i0] -> close[i0]; dias intermedios: close[k-1] -> close[k];
      dia de salida i1: close[i1-1] -> open[i1]. Entre trades, cash (retorno 0)."""
    used_syms = sorted(trades_by_sym)
    daily = {}
    for sym in used_syms:
        rows = data[sym]
        d = {}
        for t in trades_by_sym[sym]:
            i0, i1 = t['entry_i'], t['exit_i']
            for k in range(i0, i1 + 1):
                a = rows[i0]['o'] if k == i0 else rows[k - 1]['c']
                b = rows[i1]['o'] if k == i1 else rows[k]['c']
                d[rows[k]['date']] = b / a - 1
        daily[sym] = d
    alldates = sorted(set().union(*[set(d) for d in daily.values()])) if used_syms else []
    out = {}
    for dt in alldates:
        vals = [daily[s].get(dt, 0.0) for s in used_syms]
        out[dt] = sum(vals) / len(used_syms) * 100
    return out


def main():
    bundle = json.load(open(BUNDLE))
    data = load_universe()
    trades = collect_trades(data)

    print("=" * 100)
    print("PASO 1 — VALIDACION: reproduccion de cada estrategia vs bundle loteD_top5_corr.json")
    print("=" * 100)
    ok_all = True
    for key in ('cutler', 'willr5', 'golden', 'bb2', 'dip2'):
        agg = agg_from_trades(trades[key])
        b = bundle[KEY_BUNDLE[key]]['agg']
        checks = []
        for f in ('n', 'wr', 'ret_net'):
            ok = (agg[f] == b[f]) or (isinstance(b[f], float) and abs(agg[f] - b[f]) < 0.051)
            checks.append(f"{f}:{'OK' if ok else f'MISMATCH motor={agg[f]} bundle={b[f]}'}")
            ok_all &= ok
        # dd solo las estrategias engine (bb2 no expone dd en el bundle: es None)
        if b.get('dd') is not None:
            ok = abs(agg['dd'] - b['dd']) < 0.051
            checks.append("dd:" + ("OK" if ok else f"MISMATCH motor={agg['dd']} bundle={b['dd']}"))
            ok_all &= ok
        print(f"{NAMES[key]:52s} " + " | ".join(checks))

    # validacion extra: golden_cross contra el trade_sample del bundle (fechas y precios exactos)
    gc_b = bundle['golden_cross_200x50_in']['trade_sample']
    mism = 0
    for sym, blk in gc_b.items():
        mine = sorted(trades['golden'][sym], key=lambda t: (t['entry'], t['exit']))
        theirs = sorted(blk['trades'], key=lambda t: (t['entry'], t['exit']))
        if len(mine) != len(theirs):
            mism += 1
            print(f"  golden {sym}: n distinto motor={len(mine)} bundle={len(theirs)}")
            continue
        for a, b in zip(mine, theirs):
            if (a['entry'] != b['entry'] or a['exit'] != b['exit']
                    or abs(a['px_in'] - b['px_in']) > 1e-9 or abs(a['net'] - b['net']) > 1e-9):
                mism += 1
    print(f"golden_cross trade_sample vs motor: {'EXACTO' if mism == 0 else f'{mism} discrepancias'}")

    # ------------------------------------------------------------------ PASO 2 ---- correlacion diaria
    print()
    print("=" * 100)
    print("PASO 2 — SERIES DIARIAS MARK-TO-MARKET Y MATRIZ DE CORRELACION (convencion §4a top-5 viejo)")
    print("=" * 100)
    keys = ('cutler', 'willr5', 'golden', 'bb2', 'dip2')
    ds = {k: daily_mtm(trades[k], data) for k in keys}

    # exposicion: dias en mercado por estrategia
    print("\nExposicion (dias con posicion, sobre ~6700 dias habiles 2001-2026):")
    pos_days = {}
    for k in keys:
        pd_ = set()
        for sym, ts in trades[k].items():
            rows = data[sym]
            for t in ts:
                for i in range(t['entry_i'], t['exit_i'] + 1):
                    pd_.add(rows[i]['date'])
        pos_days[k] = pd_
        print(f"  {NAMES[k]:52s} {len(pd_):5d} dias ({100*len(pd_)/6771:4.1f}% del sample)")

    alldates = sorted(set().union(*[set(v) for v in ds.values()]))
    print(f"\nMatriz de correlacion DIARIA (Pearson; fechas donde al menos una estrategia tiene retorno != 0,"
          f" igual que el analisis viejo):")
    hdr = "                    " + "".join(f"{NAMES[k][:14]:>16s}" for k in keys)
    print(hdr)
    corr = {}
    for a, b in itertools.product(keys, repeat=2):
        common = [dt for dt in alldates if (ds[a].get(dt, 0) != 0 or ds[b].get(dt, 0) != 0)]
        xs = [ds[a].get(dt, 0.0) for dt in common]
        ys = [ds[b].get(dt, 0.0) for dt in common]
        corr[(a, b)] = pearson(xs, ys)
    for a in keys:
        print(f"{NAMES[a][:20]:20s}" + "".join(f"{corr[(a,b)]:>16.2f}" if a != b else f"{'1.00':>16s}" for b in keys))

    # medias y pares redundantes
    off = [corr[(a, b)] for a, b in itertools.combinations(keys, 2)]
    print(f"\nMedia off-diagonal (rho medio top-5): {sum(off)/len(off):.3f}   "
          f"(top-5 VIEJO: 0.36)")
    print("\nPares con rho > 0.7 (REDUNDANTES) y ranking completo:")
    for a, b in sorted(itertools.combinations(keys, 2), key=lambda p: -corr[p]):
        tag = " <-- REDUNDANTE" if corr[(a, b)] > 0.7 else (" <- alta" if corr[(a, b)] > 0.5 else "")
        print(f"  {NAMES[a][:40]:42s} vs {NAMES[b][:40]:42s} rho={corr[(a,b)]:+.3f}{tag}")

    # version robusta: solo fechas donde AMBAS tienen posicion (co-movimiento en simultaneo)
    print("\nRobustez — correlacion SOLO en dias con posicion simultanea de ambas:")
    for a, b in itertools.combinations(keys, 2):
        both = [dt for dt in alldates if ds[a].get(dt, 0) != 0 and ds[b].get(dt, 0) != 0]
        r_both = pearson([ds[a][dt] for dt in both], [ds[b][dt] for dt in both]) if len(both) > 3 else float('nan')
        print(f"  {NAMES[a][:26]:28s} vs {NAMES[b][:26]:28s} n_dias={len(both):5d} rho_simultaneo={r_both:+.3f}")

    # ------------------------------------------------------------------ PASO 3 ---- solapamiento
    print()
    print("=" * 100)
    print("PASO 3 — SOLAPAMIENTO DE POSICIONES SIMULTANEAS")
    print("=" * 100)
    all_days = set().union(*pos_days.values())
    n_ge2 = sum(1 for dt in all_days if sum(1 for k in keys if dt in pos_days[k]) >= 2)
    n_ge3 = sum(1 for dt in all_days if sum(1 for k in keys if dt in pos_days[k]) >= 3)
    print(f"Dias con >=1 estrategia posicionada: {len(all_days)}")
    print(f"Dias con >=2 estrategias a la vez : {n_ge2} ({100*n_ge2/len(all_days):.1f}% de los dias activos)")
    print(f"Dias con >=3 estrategias a la vez : {n_ge3} ({100*n_ge3/len(all_days):.1f}%)")

    # solapamiento por par (cualquier simbolo) y por par mismo-simbolo
    print("\nSolapamiento por par (dias con posicion simultanea en >=1 simbolo compartido / dias activos de A):")
    for a, b in itertools.combinations(keys, 2):
        inter = pos_days[a] & pos_days[b]
        syms_a = set(trades[a]); syms_b = set(trades[b])
        shared = syms_a & syms_b
        # mismo simbolo: posicion en el MISMO etf el mismo dia
        same_sym_days = 0
        for sym in shared:
            da = set()
            rows = data[sym]
            for t in trades[a][sym]:
                for i in range(t['entry_i'], t['exit_i'] + 1):
                    da.add(rows[i]['date'])
            db = set()
            for t in trades[b][sym]:
                for i in range(t['entry_i'], t['exit_i'] + 1):
                    db.add(rows[i]['date'])
            same_sym_days += len(da & db)
        print(f"  {NAMES[a][:30]:32s} vs {NAMES[b][:30]:32s} inter={len(inter):5d} "
              f"({100*len(inter)/max(len(pos_days[a]),1):4.1f}% de A) | mismo-simbolo ({','.join(sorted(shared)) or '-'}): {same_sym_days} dias")

    # ------------------------------------------------------------------ PASO 4 ---- crisis
    print()
    print("=" * 100)
    print("PASO 4 — ESTRES: ¿fallan juntas en el evento que importa? (feb-mar 2020 y 2008)")
    print("=" * 100)
    WINDOWS = {
        'feb-mar 2020': {'2020-02', '2020-03'},
        '2008-09 (GFC)': {f'{y}-{m:02d}' for y in (2008, 2009) for m in range(1, 13)},
        '2022 completo': {'2022-%02d' % m for m in range(1, 13)},
    }
    for wname, months in WINDOWS.items():
        print(f"\nVentana {wname} (entradas del trade dentro de la ventana):")
        for k in keys:
            by_sym = defaultdict(list)
            for sym, ts in trades[k].items():
                for t in ts:
                    if t['entry'][:7] in months:
                        by_sym[sym].append(t)
            trs = [t for ts in by_sym.values() for t in ts]
            if not trs:
                print(f"  {NAMES[k][:40]:42s} sin trades en la ventana")
                continue
            prod = 1.0
            for sym, ts in by_sym.items():
                e = 1.0
                for t in ts:
                    e *= (1 + t['net'] / 100)
                prod *= e
            geo = (prod ** (1 / len(by_sym)) - 1) * 100
            wr = 100 * sum(1 for t in trs if t['gross'] > 0) / len(trs)
            print(f"  {NAMES[k][:40]:42s} n={len(trs):3d} wr={wr:5.1f}% geo_ventana={geo:+7.1f}%")

    # ------------------------------------------------------------------ PASO 5 ---- veredicto
    print()
    print("=" * 100)
    print("PASO 5 — VEREDICTO")
    print("=" * 100)
    red = [(a, b) for a, b in itertools.combinations(keys, 2) if corr[(a, b)] > 0.7]
    if not red:
        print("Ningun par supera rho=0.7.")
    else:
        for a, b in red:
            print(f"PAR REDUNDANTE: {NAMES[a]} <-> {NAMES[b]} (rho={corr[(a,b)]:+.3f})")
    print(f"\nrho medio top-5 post-fix: {sum(off)/len(off):.3f} vs 0.36 del top-5 viejo.")


if __name__ == '__main__':
    main()
