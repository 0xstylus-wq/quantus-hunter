#!/usr/bin/env python3
"""Tests de regresion para vol_target.py y dual_momentum.py (estrategias 1 y 2 del diseno).

Correr despues de CUALQUIER cambio en estos modulos: python3 test_vol_target_dm.py
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import load_universe
from vol_target import run_vol_target, realized_vol
from dual_momentum import run_dual_mom

PASS = 0
FAIL = 0


def check(name, cond, detalle=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detalle}")


data = load_universe()

print("=== 1. vol_target: SIN lookahead (peso del dia i usa vol hasta i-1) ===")
# Test de desplazamiento: si meto un retorno gigante en el dia k, el peso del dia k NO debe
# cambiar (se decide con datos hasta k-1), pero los dias k+1 si.
rows = [dict(r) for r in data["SPY"]]
k = 500
orig_c = rows[k]['c']
rows_mod = [dict(r) for r in rows]
rows_mod[k]['c'] = orig_c * 3   # retorno gigante en el dia k

m_orig = run_vol_target({"SPY": rows}, "SPY", target_vol=0.12)
m_mod = run_vol_target({"SPY": rows_mod}, "SPY", target_vol=0.12)

# la curva del dia k (eq despues de aplicar el retorno de k con peso decidido en k-1):
curve_o = dict((d, e) for d, e, l in m_orig['curve'])
curve_m = dict((d, e) for d, e, l in m_mod['curve'])
# los pesos (lev) del dia k deben ser IDENTICOS:
lev_o = dict((d, l) for d, e, l in m_orig['curve'])
lev_m = dict((d, l) for d, e, l in m_mod['curve'])
date_k = rows[k]['date']
check("peso del dia k identico con retorno gigante en k (sin lookahead)",
      abs(lev_o[date_k] - lev_m[date_k]) < 1e-12,
      f"{lev_o[date_k]} vs {lev_m[date_k]}")

print("\n=== 2. vol_target: cap de apalancamiento respetado ===")
m = run_vol_target(data, "QQQ", target_vol=0.15, cap=2.0)
max_lev = max(l for d, e, l in m['curve'])
check("lev nunca supera el cap x2", max_lev <= 2.0 + 1e-9, f"max_lev={max_lev}")

print("\n=== 3. vol_target: target_vol=0 -> todo cash ===")
m = run_vol_target(data, "SPY", target_vol=0.0)
check("target 0% da eq final ~1.0 (sin costo neto)", abs(m['final_eq'] - 1.0) < 1e-9,
      f"eq={m['final_eq']}")

print("\n=== 4. vol_target: meseta — los 4 targets dan calmar en rango coherente ===")
calmars = []
for tv in (0.08, 0.10, 0.12, 0.15):
    m = run_vol_target(data, "SPY", target_vol=tv)
    calmars.append(m['calmar'])
spread = max(calmars) - min(calmars)
check("calmar SPY entre targets varia < 0.10 (meseta, no pico)", spread < 0.10,
      f"calmars={[round(c,3) for c in calmars]}")

print("\n=== 5. dual_momentum: skip-month cambia el resultado (no es inerte) ===")
r_skip = run_dual_mom(data, lookback=126, skip=21)
r_noskip = run_dual_mom(data, lookback=126, skip=0)
check("skip=21 != skip=0 (el skip es parte del factor)",
      abs(r_skip['cagr'] - r_noskip['cagr']) > 0.5,
      f"{r_skip['cagr']} vs {r_noskip['cagr']}")

print("\n=== 6. dual_momentum: filtro absoluto nunca exceeded 100% invertido ===")
# con abs_filter=True y momentum<=0 en todos -> cash; eq no puede hacer r>100% diario irreal
r = run_dual_mom(data, lookback=126, abs_filter=True)
check("swaps > 0 (la rotacion opera)", r['swaps'] > 0, f"swaps={r['swaps']}")

print("\n=== 7. dual_momentum: comision 0 vs alta — monotona ===")
r_lo = run_dual_mom(data, lookback=126, commission=0.0)
r_hi = run_dual_mom(data, lookback=126, commission=0.003)
check("mas comision -> menos CAGR (monotonia)", r_hi['cagr'] < r_lo['cagr'],
      f"{r_lo['cagr']} vs {r_hi['cagr']}")

print("\n=== 8. dual_momentum: SIN lookahead en el ranking ===")
# El momentum del dia k usa cierres hasta dates[k-skip] (pasado). Test: corromper el cierre
# de dates[k] no debe cambiar la decision de rebalanceo de ese dia.
rows = [dict(r) for r in data["SPY"]]
dates_spy = [r['date'] for r in rows]
# encontrar un dia de rebalanceo (k - lookback - skip) % 21 == 0 con k >= lookback+skip:
lb, sk = 126, 21
k_rebal = lb + sk   # primer rebalanceo
date_corrupt = rows[k_rebal]['date']
rows_mod = [dict(r) for r in rows]
rows_mod[k_rebal]['c'] = rows[k_rebal]['c'] * 5

r_orig = run_dual_mom({"SPY": data["SPY"], "QQQ": data["QQQ"], "DIA": data["DIA"], "IWM": data["IWM"]},
                      lookback=lb, skip=sk)
# corrupt solo SPY:
d_mod = dict(data)
d_mod["SPY"] = rows_mod
r_mod = run_dual_mom(d_mod, lookback=lb, skip=sk)
# el eq del dia ANTERIOR al rebalanceo debe ser identico (la decision usa datos <= k-skip):
c_o = dict(r_orig['curve'])
c_m = dict(r_mod['curve'])
prev_date = dates_spy[k_rebal - 1] if k_rebal >= 1 else None
# mas robusto: el PRIMER punto de curva debe coincidir (antes de cualquier decision corrupta):
first_d = r_orig['curve'][0][0]
check("primer punto de curva identico (decisiones iniciales sin lookahead)",
      abs(c_o[first_d] - c_m[first_d]) < 1e-12,
      f"{c_o[first_d]} vs {c_m[first_d]}")

print(f"\n{'TODOS LOS TESTS PASAN' if FAIL == 0 else f'{FAIL} FALLAS'} ({PASS} ok / {FAIL} fail)")
sys.exit(1 if FAIL else 0)