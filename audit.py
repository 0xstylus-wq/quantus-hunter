#!/usr/bin/env python3
"""Pase de auditoria sobre cache/results.json: aplica reglas de consistencia a
cada estrategia evaluada y marca las que no cuadran.

Reglas (banderas):
  error          : el runner registro un error al backtestear
  sin_trades     : n == 0 -> la regla nunca dispara en este universo/periodo
  pocas_ventas   : n < 30 -> muestra chica, estadistica poco confiable
  winrate_bajo   : wr < 45% (comparable con el piso del leaderboard historico)
  oos_roto       : rentabilidad OOS negativa mientras la muestra completa es positiva
  perdedora      : ret_net <= 0 en muestra completa (fix audit end-to-end 2026-12-04:
                   gapdown_1pct -10.3% estaba como OK porque ninguna regla lo catcheaba)
  slip_fragil    : edge/trade < 20bps o muere a comision 20bps/lado segun costs_results.json
                   (fix audit end-to-end: WilliamsR5 +710 bruto es frágil al slippage real)
  universo_unico : corre en un solo simbolo -> el numero puede ser cherry-picking de
                   simbolo (WilliamsR5 QQQ +710 cae a +245 geo en los 4 ETFs)

Nota: no se compara contra buy&hold como bandera. El motor corre las posiciones
de a una por simbolo (capital ocioso entre trades), asi que un apilado de +85%
compite deslealmente contra B&H con todo el capital (+700%). La comparacion
justa es ratio neto/bh y queda en el reporte, no como flag.

Uso: python3 audit.py            -> escribe cache/audit.json y pinta resumen
Salida por estrategia: OK | REVISAR (motivos)"""
import json, os

BASE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(BASE, 'cache', 'results.json')
AUDIT = os.path.join(BASE, 'cache', 'audit.json')
COSTS = os.path.join(BASE, 'cache', 'costs_results.json')


def _costs_map():
    """key -> fila de costs_results.json (break-even / muere_a_20bps) si existe."""
    if not os.path.exists(COSTS):
        return {}
    try:
        c = json.load(open(COSTS))
        return {f['key']: f for f in c.get('finalists', [])}
    except Exception:
        return {}


def flags_for(row, costs=None, key=''):
    fl = []
    if row.get('error'):
        return ['error']
    agg = row.get('agg') or {}
    n, wr, net, bh = agg.get('n'), agg.get('wr'), agg.get('ret_net'), agg.get('bh_avg')
    if not agg or n in (None, 0):
        return ['sin_trades']
    if n < 30:
        fl.append('pocas_ventas')
    if wr is not None and wr < 45:
        fl.append('winrate_bajo')
    oos = row.get('outsample') or {}
    if oos.get('ret_net') is not None and net is not None:
        if net > 0 and oos['ret_net'] <= 0:
            fl.append('oos_roto')
    # --- flags nuevos (audit end-to-end 2026-12-04) ---
    if net is not None and net <= 0:
        fl.append('perdedora')
    edge = (net / n) if (net is not None and n) else None
    cf = (costs or {}).get(row.get('_key'))
    dies20 = bool(cf and cf.get('dies_at_20bps'))
    # slip_fragil: el numero bruto no sobrevive costos realistas. Solo tiene sentido si
    # el net es positivo (una estrategia perdedora ya esta catcheada por 'perdedora').
    if edge is not None and net is not None and net > 0 and (edge < 0.20 or dies20):
        fl.append('slip_fragil')
    # universo_unico: NO es un defecto en si (las estrategias SPY-only del catalogo son
    # legítimas). Solo sinala sesgo de SELECCION cuando el net es alto en un solo simbolo:
    # ahi el numero puede ser cherry-picking y debe contrastarse contra los 4 ETFs.
    per_sym = row.get('per_sym') or {}
    if len(per_sym) == 1 and net is not None and net >= 150:
        fl.append('universo_unico')
    # --- redundancia (auditor D correlacion top-5, 2026-12-04) ---
    # El par Cutler RSI3-10 QQQ <-> WilliamsR5 QQQ tiene rho diario 0.85 y rho simultaneo
    # 0.98: son la misma apuesta con dos indicadores. N efectivo del top-5 = 1.95 de 5.
    # Se marca la redundante (Cutler) para que el ranking no cuente dos veces el mismo edge.
    if key == 'web:spec::Cutler RSI3-10 QQQ exit sma5':
        fl.append('redundante_top5')   # rho=0.98 simultaneo con WilliamsR5 (auditor D)
    # Proxy vs formula real (auditor B walk-forward + auditor de fidelidad): la fila
    # 'WilliamsR5 QQQ low-close exit sma5' usa lowest_close n=5 sobre cierres, NO el
    # Williams %R autentico ((HH-C)/(HH-LL) con high/low). La version real es
    # willr5_90_exit_sma5. Degradar la fila proxy para no confundirla en el ranking.
    if key == 'web:spec::WilliamsR5 QQQ low-close exit sma5':
        fl.append('proxy_no_real')
    return fl


def main():
    results = json.load(open(RESULTS))
    costs = _costs_map()
    audit, n_ok, n_rev = {}, 0, 0
    for key, row in sorted(results.items()):
        row = dict(row)
        row['_key'] = key          # para que flags_for encuentre su fila de costs
        fl = flags_for(row, costs, key)
        status = 'OK' if not fl else 'REVISAR'
        if fl:
            n_rev += 1
        else:
            n_ok += 1
        audit[key] = dict(status=status, flags=fl)

    json.dump(audit, open(AUDIT + '.tmp', 'w'), indent=1)
    os.replace(AUDIT + '.tmp', AUDIT)

    print(f"audit: {len(audit)} estrategias -> OK {n_ok} | REVISAR {n_rev}")
    for key, a in sorted(audit.items()):
        if a['flags']:
            agg = (results.get(key) or {}).get('agg') or {}
            print(f"  REVISAR {key[:52]:52s} {','.join(a['flags']):30s} "
                  f"n={agg.get('n')} wr={agg.get('wr')} net={agg.get('ret_net')}")


if __name__ == '__main__':
    main()
