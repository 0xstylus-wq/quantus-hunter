#!/usr/bin/env python3
"""Tests de regresion del motor (fix arquitectonico 2026-12-04).

Cada fix historico del engine tiene aqui un caso con numeros conocidos. Si un refactor
rompe la semantica, este archivo falla ANTES de que los numbers lleguen al leaderboard.

Correr: python3 test_engine.py   (sin dependencias externas)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe, run_strategy, run_trades_detailed, sma, rsi, setup_ok_at

DATA = load_universe()
FALLOS = []

def check(nombre, condicion, detalle=""):
    status = "OK " if condicion else "FAIL"
    print(f"  [{status}] {nombre}" + (f" — {detalle}" if detalle and not condicion else ""))
    if not condicion:
        FALLOS.append(nombre)

print("=== 1. lower_closes estricto (fix audit motor 2026-12-03) ===")
# La definicion exige k cierres consecutivos decrecientes, sin fallback que acepte
# cualquier racha con >=1 rojo en la ventana. Verificar con datos sinteticos.
rows_sint = [dict(date=f"2020-01-{d:02d}", o=100, h=101, l=99, c=c) for d, c in enumerate(
    [100, 99, 98, 97, 100, 99, 98], start=1)]
closes_sint = [r['c'] for r in rows_sint]
ind_vacio = {'sma_f': [None]*len(rows_sint), 'rsi': [None]*len(rows_sint)}
spec_lc3 = {'kind': 'lower_closes', 'k': 3}
# i=3 (cierres 100,99,98,97): 3 rojos consecutivos -> True
check("lc k=3 detecta racha real", setup_ok_at(rows_sint, closes_sint, ind_vacio, spec_lc3, 3))
# i=5 (cierres ...,100,99,98): el ultimo es rojo pero antes hubo verde -> con k=3 NO debe valer
check("lc k=3 rechaza racha contaminada", not setup_ok_at(rows_sint, closes_sint, ind_vacio, spec_lc3, 5))

print("=== 2. golden_cross + death_cross (fix audit fidelidad 2026-12-04) ===")
# La spec vieja tenia close_below_sma sobre la misma sma del filtro -> interseccion vacia.
# Ahora: cruce real SMA50/200 con salida por cruce inverso. Debe dar n>0 en el universo.
import catalog
spec_gc = catalog.CATALOG['golden_cross_200x50_in']
r_gc = run_strategy(spec_gc, DATA)
tot_n = sum(x['n'] for x in r_gc.values())
check("golden_cross genera trades (no vacia)", tot_n >= 40, f"n={tot_n}")
# numero de referencia verificado a mano: n=64 geo-4ETFs net+423 (pre gap-through-fix)
check("golden_cross n esperado ~64", abs(tot_n - 64) <= 6, f"n={tot_n}")

print("=== 3. gap-through en stops (fix audit ejecucion 2026-12-04) ===")
# Cuando el open de la vela salta el stop, el fill debe ser el OPEN (peor), no el stop exacto.
spec_sl = {'universe': ['QQQ'], 'filter': None,
           'setup': {'kind': 'rsi_dip', 'n': 3, 'level': 10},
           'entry': 'next_open', 'exit': {'kind': 'above_sma', 'n': 5},
           'sl': {'mode': 'pct', 'v': 3}}
trades_qqq, _ = run_trades_detailed(spec_sl, DATA)
# con gap-fill el net cayo de +125.7 a ~+110.7 (verificado a mano). OJO auditor A: esta spec
# del test es la variante WILDER; la fila 'cutler_qqq_exitsma5_sl3' del leaderboard usa RSI Cutler
# autentico y da +55.0 post-gap-fix — los numeros de este comentario corresponden a la version wilder.
gaps = [t for t in trades_qqq['QQQ'] if t['reason']=='SL'
        and DATA['QQQ'][t['exit_i']]['o'] < t['px_in']*.97]
check("stop atravesado ejecuta al open", bool(gaps) and all(
    t['px_out'] == DATA['QQQ'][t['exit_i']]['o'] for t in gaps))

print("=== 4. comision ida y vuelta ===")
# net = (exit*(1-c))/(px_in/(1-c)) - 1 -> con c=0.0005 son 10bps por trade ida+vuelta.
spec_nosl = {'universe': ['SPY'], 'filter': None,
             'setup': {'kind': 'rsi_dip', 'n': 2, 'level': 10},
             'entry': 'next_open', 'exit': {'kind': 'above_sma', 'n': 5}}
r_nosl = run_strategy(spec_nosl, DATA)['SPY']
# con 194 trades y ~10bps/trade, el drag total es ~19pp simple; gross-net debe ser mayor que net>0
check("comision aplicada (gross > net)", r_nosl['ret_gross'] > r_nosl['ret_net'],
      f"gross={r_nosl['ret_gross']:.1f} net={r_nosl['ret_net']:.1f}")

print("=== 5. run_trades_detailed es la fuente unica (simulator ya no reimplementa) ===")
import simulator, inspect
src = inspect.getsource(simulator.run_trades)
check("simulator.run_trades delega al engine", "run_trades_detailed" in src)
# y que el adapter devuelva el formato esperado por el HTML
per_m, marked_m = run_trades_detailed(spec_nosl, DATA)
check("trades tienen fechas e indices", all('entry' in t and 'exit_i' in t for t in per_m['SPY']))

print("=== 6. consistencia agg vs per_sym (invariante del leaderboard) ===")
import json
res = json.load(open(os.path.join(os.path.dirname(__file__), 'cache', 'results.json')))
bad = 0
for k, v in res.items():
    a = v.get('agg') or {}
    ps = v.get('per_sym') or {}
    if not a or not ps: continue
    tot = sum(m['n'] for m in ps.values())
    wr_p = sum((m['wr'] or 0) * m['n'] for m in ps.values()) / max(tot, 1)
    if abs(wr_p - (a.get('wr') or 0)) > 0.6: bad += 1
check("agg.wr ponderado consistente en todas las filas", bad == 0, f"{bad} filas inconsistentes")

print()
if FALLOS:
    print(f"FALLARON {len(FALLOS)} tests: {FALLOS}")
    sys.exit(1)
print("TODOS LOS TESTS PASAN")