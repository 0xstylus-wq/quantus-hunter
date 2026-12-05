#!/usr/bin/env python3
"""Evidencia para la auditoria multiagente: cache/audit_evidence.json.

Por cada estrategia en results.json arma un dossier con TODO lo que un quant
senior miraria antes de firmar:
  - spec declarativa completa (regla exacta) + familia/tipo
  - metricas agregadas + por simbolo + IS/OOS (2016)
  - trades individuales reconstruidos con fechas (run_trades del simulador,
    que replica el loop de engine.run_strategy) -> muestra representativa:
    peores 8, mejores 8 y primeros 8 para inspeccion manual
  - contexto de fuente (url del post/tweet original si es spec web)
  - flags actuales del audit propio (para contrastar)

Uso: python3 evidence.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_strategy  # noqa: E402
from catalog import CATALOG  # noqa: E402
from simulator import run_trades  # noqa: E402

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, 'cache', 'audit_evidence.json')


def main():
    data = load_universe()
    results = json.load(open(os.path.join(BASE, 'cache', 'results.json')))
    audit = json.load(open(os.path.join(BASE, 'cache', 'audit.json'))) \
        if os.path.exists(os.path.join(BASE, 'cache', 'audit.json')) else {}
    q = json.load(open(os.path.join(BASE, 'cache', 'queue.json')))

    # specs por clave de results: catalog + cola web (engine-style)
    specs = {name: spec for name, spec in CATALOG.items()
             if 'kind_bb' not in spec and 'kind_bb2' not in spec}
    url_of = {}
    for k, v in q.items():
        if v.get('spec'):
            specs[k.replace('spec::', '')] = v['spec']
            url_of[k.replace('spec::', '')] = (v.get('url'), v.get('title'))

    dossier = {}
    for key, row in results.items():
        name = key[4:] if key.startswith('web:') else key
        spec = specs.get(name) or specs.get(key)
        entry = dict(
            kind=row.get('kind'), agg=row.get('agg'), per_sym=row.get('per_sym'),
            insample=row.get('insample'), outsample=row.get('outsample'),
            error=row.get('error'), audit_flags=audit.get(key, {}),
            spec=spec, source=url_of.get(name))
        if row.get('error'):
            dossier[key] = entry
            continue
        # trades con fechas: solo engine-style (las bb corren por otro runner)
        if spec and 'kind_bb' not in str(spec):
            try:
                tr, _ = run_trades(spec, data)
                sample = {}
                for sym, tl in tr.items():
                    worst = sorted(tl, key=lambda t: t['net'])[:8]
                    best = sorted(tl, key=lambda t: -t['net'])[:8]
                    first = tl[:8]
                    # dedupe conservando orden de aparicion
                    seen = set(); merged = []
                    for t in first + worst + best:
                        k2 = (t['entry'], t['exit'])
                        if k2 not in seen:
                            seen.add(k2); merged.append(t)
                    sample[sym] = dict(total=len(tl), trades=merged)
                entry['trade_sample'] = sample
            except Exception as e:
                entry['trade_sample_err'] = str(e)[:100]
        else:
            entry['note_runner'] = 'corre por runner bb_extra/bb_extra2 (sin fechas de trade expuestas)'
        dossier[key] = entry

    # resumen global para los agentes: reglas del motor que hay que auditar contra codigo
    meta = dict(
        n_strategies=len(dossier),
        engine_rules=dict(
            commission=0.0005,
            entry_default='next_open (apertura siguiente a la señal de cierre)',
            same_close='entrada al mismo cierre si spec[entry]==same_close',
            sl_check='SL se evalua contra el LOW de cada vela desde la entrada inclusive; orden SL antes que TP dentro de la misma vela (pesimista)',
            exit_above_sma='sale a la APERTURA de la primera vela j>e donde el cierre anterior supero la SMA (usa sma[j-1])',
            oos_split='_split corta filas por anio<2016 / >=2016 y corre run_strategy sobre cada mitad INDEPENDIENTE (warmup de indicadores reinicia en OOS)',
            overlap='una sola posicion a la vez por simbolo: setups durante posicion abierta se ignoran; re-entrada al dia siguiente de salir',
            agg_metric='ret_net agregado = media GEOMETRICA de las rentabilidades acumuladas por simbolo (no suma de P&L), capital 100% en posicion, cash entre trades',
        ),
        files=dict(engine='hunting/engine.py', catalog='hunting/catalog.py',
                   runner='hunting/run_all.py', bb_runners='hunting/bb_extra.py hunting/bb_extra2.py',
                   simulator_loop='hunting/simulator.py::run_trades'))
    payload = dict(meta=meta, strategies=dossier)
    with open(OUT + '.tmp', 'w') as f:
        json.dump(payload, f, indent=1)
    os.replace(OUT + '.tmp', OUT)
    print(f"escrito {OUT}: {len(dossier)} estrategias")


if __name__ == '__main__':
    main()
