#!/usr/bin/env python3
"""Runner: backtestea catalog.py + queue.json (pendientes) y escribe leaderboard."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_strategy, oos_check, sweep_missing_sl, _split
from catalog import CATALOG

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'cache', 'results.json')
QUEUE = os.path.join(BASE, 'cache', 'queue.json')


def summarize(per_sym):
    """Agrega todos los símbolos de una corrida en un solo número comparable."""
    tot_n = sum(m['n'] for m in per_sym.values())
    if not tot_n:
        return None
    wr = sum((m['wr'] or 0) * m['n'] for m in per_sym.values()) / tot_n
    # media geométrica de rentabilidades por símbolo (equi-ponderada)
    prod_g = prod_n = 1.0
    dds, bhs = [], []
    for m in per_sym.values():
        prod_g *= (1 + m['ret_gross'] / 100); prod_n *= (1 + m['ret_net'] / 100)
        dds.append(m['dd']); bhs.append(m['bh'])
    return dict(n=tot_n, wr=round(wr, 1),
                ret_gross=round((prod_g ** (1/len(per_sym)) - 1) * 100, 1),
                ret_net=round((prod_n ** (1/len(per_sym)) - 1) * 100, 1),
                dd=round(max(dds), 1), bh_avg=round(sum(bhs)/len(bhs), 0))


def _sym_bh(data):
    """B&H real promedio del universo (igual que summarize), para no hardcodear 736."""
    bhs = []
    for sym, rows in data.items():
        if len(rows) > 40:
            bhs.append((rows[-1]['c'] / rows[30]['c'] - 1) * 100)
    return sum(bhs)/len(bhs) if bhs else 736


def _bb_agg(spec, data_part, use_bb):
    """Corre el runner bb correspondiente sobre un subuniverso (para IS/OOS comparable al motor)."""
    from bb_extra import bb_reversion
    from bb_extra2 import make_fns as mk2, run_bb_kind
    per = {}
    for sym in ("SPY", "QQQ", "DIA", "IWM"):
        if sym not in data_part: continue
        rows = data_part[sym]
        if use_bb == 'kind_bb':
            b = bb_reversion(rows, **spec['kind_bb'])
        else:
            buy, ex = mk2(spec['kind_bb2'])(rows)
            b = run_bb_kind(rows, buy, ex)
        per[sym] = dict(n=b['n'], wr=b['wr'], ret_net=b['net'])
    tot_n = sum(p['n'] for p in per.values())
    if not tot_n: return None
    prod = 1.0
    for p in per.values(): prod *= (1 + p['ret_net'] / 100)
    return dict(n=tot_n, wr=round(sum((p['wr'] or 0)*p['n'] for p in per.values())/tot_n, 1),
                ret_gross=None, ret_net=round((prod**(1/len(per))-1)*100, 1), dd=None, bh_avg=None)


def main():
    data = load_universe()
    results = {}
    if os.path.exists(OUT):
        try: results = json.load(open(OUT))
        except Exception: pass

    done_keys = set(results.keys())

    # 1) catálogo curado
    from bb_extra import bb_reversion
    from bb_extra2 import BB_CATALOG, make_fns as make_fns2, run_bb_kind
    for name, spec in CATALOG.items():
        if name in done_keys: continue
        if 'kind_bb' in spec:
            per = {}
            for sym in ("SPY", "QQQ", "DIA", "IWM"):
                b = bb_reversion(data[sym], **spec['kind_bb'])
                per[sym] = dict(n=b['n'], wr=b['wr'], ret_gross=b['gross'], ret_net=b['net'], dd=b['dd'], bh=0)
            agg_n = sum(p['n'] for p in per.values())
            prodg = prod = 1.0
            for p in per.values():
                prod *= (1 + p['ret_net'] / 100); prodg *= (1 + p['ret_gross'] / 100)
            row = dict(kind='catalog_bb', agg=dict(n=agg_n, wr=round(sum((p['wr'] or 0)*p['n'] for p in per.values())/max(agg_n,1),1),
                     ret_gross=round((prodg**(1/len(per))-1)*100,1), ret_net=round((prod**(1/len(per))-1)*100,1),
                     dd=max(p['dd'] for p in per.values()), bh_avg=int(_sym_bh(data))))
            # OOS con la misma convencion del motor (audit F2): correr el runner sobre cada mitad
            parts = _split(data, 2016)
            row['insample'], row['outsample'] = _bb_agg(spec, parts['IS'], use_bb='kind_bb'), _bb_agg(spec, parts['OOS'], use_bb='kind_bb')
        elif 'kind_bb2' in spec:
            per = {}
            for sym in ("SPY", "QQQ", "DIA", "IWM"):
                buy, ex = make_fns2(spec['kind_bb2'])(data[sym])
                b = run_bb_kind(data[sym], buy, ex)
                per[sym] = dict(n=b['n'], wr=b['wr'], ret_gross=b['gross'], ret_net=b['net'], dd=b['dd'], bh=0)
            agg_n = sum(p['n'] for p in per.values())
            prodg = prod = 1.0
            for p in per.values():
                prod *= (1 + p['ret_net'] / 100); prodg *= (1 + p['ret_gross'] / 100)
            row = dict(kind='catalog_bb2', agg=dict(n=agg_n, wr=round(sum((p['wr'] or 0)*p['n'] for p in per.values())/max(agg_n,1),1),
                     ret_gross=round((prodg**(1/len(per))-1)*100,1), ret_net=round((prod**(1/len(per))-1)*100,1),
                     dd=max(p['dd'] for p in per.values()), bh_avg=int(_sym_bh(data))))
            parts = _split(data, 2016)
            row['insample'], row['outsample'] = _bb_agg(spec, parts['IS'], use_bb='kind_bb2'), _bb_agg(spec, parts['OOS'], use_bb='kind_bb2')
        else:
            r = run_strategy(spec, data)
            oos = {tag: run_strategy(spec, part) for tag, part in _split(data, 2016).items()}
            row = dict(kind='catalog', per_sym={s: summarize({s: r[s]}) for s in r},
                       agg=summarize(r),
                       insample=summarize(oos['IS']),
                       outsample=summarize(oos['OOS']))
        if row['agg']:
            results[name] = row
            oosn = (row.get('outsample') or {}).get('ret_net')
            print(f"{name:32s} n={row['agg']['n']:4d} wr={row['agg']['wr']:5.1f}% "
                  f"net={row['agg']['ret_net']:+7.1f}% dd={row['agg']['dd']:5.1f}% | OOS net={oosn}%")

    # 2) cola de descubrimiento: specs generados manualmente desde hallazgos aprobados
    if os.path.exists(QUEUE):
        q = json.load(open(QUEUE))
        for key, item in q.items():
            spec_key = 'web:' + key[:60]
            if spec_key in done_keys or not item.get('spec'):
                continue
            if item.get('status') == 'descartada':   # FIX dedup 2026-12-04: no regenerar duplicados/muertos
                continue
            try:
                r = run_strategy(item['spec'], data)
            except Exception as e:
                print(f"web spec ERR {key[:40]}: {str(e)[:80]}")
                results[spec_key] = dict(kind='web', url=item['url'], agg=None, error=str(e)[:120])
                continue
            oos_parts = _split(data, 2016)
            row = dict(kind='web', url=item['url'], agg=summarize(r),
                       per_sym={s: summarize({s: r[s]}) for s in r},
                       insample=summarize(run_strategy(item['spec'], oos_parts['IS'])),
                       outsample=summarize(run_strategy(item['spec'], oos_parts['OOS'])))
            if row['agg']:
                results[spec_key] = row

    json.dump(results, open(OUT + '.tmp', 'w'), indent=1)
    os.replace(OUT + '.tmp', OUT)

    # leaderboard
    ranked = sorted(((k, v['agg']) for k, v in results.items() if v.get('agg')),
                    key=lambda x: -x[1]['ret_net'])
    print("\n=== LEADERBOARD (neto, media geométrica por símbolo) ===")
    print(f"{'estrategia':40s} {'trades':>6s} {'win%':>5s} {'bruto%':>7s} {'neto%':>7s} {'DD%':>5s} {'B&H%':>6s}")
    for k, a in ranked:
        print(f"{k[:40]:40s} {a['n']:6d} {a['wr']:5.1f} {a['ret_gross']:+7.1f} {a['ret_net']:+7.1f} {a['dd']:5.1f} {a['bh_avg']:+6.0f}")


if __name__ == '__main__':
    main()
