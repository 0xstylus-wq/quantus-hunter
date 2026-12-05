#!/usr/bin/env python3
"""Regresión P0-1 para bb_extra2: drawdown mark-to-market diario.

El runner de familias bb (IBS/Williams/CMO/Bollinger) medía el dd solo en las fronteras
de trade, igual que el engine antes del fix. Este test verifica que:
  1. run_bb_kind reporta dd >= dd_exit_only siempre (el MTM nunca puede ser menor).
  2. En una posición larga con caída intra-trade profunda y recuperación al cierre, el dd
     reportado refleja la caída marksueña, no la de frontera (que sería ~0).
  3. daily_equity reproduce el patrimonio final del libro y es monótona en las barras planas.
  4. El dd MTM coincide con el calculado directamente por engine._mtm_drawdown sobre los
     mismos trades (fuente única de la convención).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bb_extra2 import run_bb_kind, daily_equity, make_fns
from engine import _mtm_drawdown, COMMISSION


def synthetic(rows_ohlc):
    """rows = list of (date,o,h,l,c)."""
    return [dict(date=d, o=o, h=h, l=l, c=c) for d, o, h, l, c in rows_ohlc]


def test_mtm_detecta_caida_intra_trade():
    print("\n=== 1. dd MTM detecta la caída que la frontera de trade no ve ===")
    # Entrada en el open de la barra 31 (~100). El precio cae a 60 y SE QUEDA ahí al cierre
    # (la posición sigue abierta): la convención vieja solo miraba fronteras de trade y
    # reportaba ~0; el MTM diario marca el patrimonio al cierre de cada rueda.
    # El loop del runner evalúa señales desde i=30; la caída debe caer DESPUÉS de la entrada.
    rows = synthetic([(f"2020-01-{i+1:02d}", 100.0, 101.0, 99.0, 100.0) for i in range(31)])
    rows += synthetic([("2020-02-01", 100.0, 100.5, 60.0, 62.0)])      # caída profunda (índice 31)
    rows += synthetic([(f"2020-03-{i:02d}", 62.0, 62.5, 61.5, 62.0) for i in range(2, 8)])
    buy = lambda i: i == 30          # señal en la barra 30 -> entrada open de la 31 (antes del crash)
    exit_fn = lambda j, closes: False   # nunca sale -> cierra OPEN al final
    r = run_bb_kind(rows, buy, exit_fn)
    assert r["n"] == 1, r
    dd_exit, dd_mtm = r["dd_exit_only"], r["dd"]
    print(f"  dd frontera (convención vieja): {dd_exit}%")
    print(f"  dd MTM diario (reportado):      {dd_mtm}%")
    assert dd_mtm > dd_exit, "el MTM debe ser >= que la convención de frontera"
    # Entrada ~100 -> cierre 62: caída marksueña ~38%.
    assert dd_mtm >= 35.0, f"dd MTM esperaba >=35%, obtenido {dd_mtm}"
    print("  [OK] la posición abierta en pérdida aparece solo con mark-to-market")


def test_convencion_es_al_cierre():
    print("\n=== 1b. La convención marca al cierre: caídas intrabar que recuperan no se ven ===")
    # Documenta el alcance real del fix (no es un bug nuevo, es la convención del motor y
    # del libro lab): una barra con low profundo pero cierre recuperado NO incrementa el dd.
    from engine import _mtm_drawdown, COMMISSION
    base = [dict(date=f"2020-01-{i+1:02d}", o=100.0, h=101.0, l=99.0, c=100.0) for i in range(31)]
    crash_recovers = base + [dict(date="2020-02-01", o=100.0, h=100.5, l=60.0, c=99.0)]
    dd_rec, _ = _mtm_drawdown(crash_recovers, [dict(entry_i=31, exit_i=31, px_in=100.0, net=-1.0)], 1, COMMISSION)
    crash_persists = base + [dict(date="2020-02-01", o=100.0, h=100.5, l=60.0, c=62.0)]
    dd_per, _ = _mtm_drawdown(crash_persists, [dict(entry_i=31, exit_i=31, px_in=100.0, net=-38.0)], 1, COMMISSION)
    print(f"  low=60 con cierre recuperado (99): dd={dd_rec:.2f}%")
    print(f"  low=60 con cierre en pérdida (62): dd={dd_per:.2f}%")
    assert dd_rec < 5.0 and dd_per > 30.0, "la convención debe ser de cierre, no intrabar"
    print("  [OK] alcance documentado: MTM de cierres (limitación intrabar conocida)")


def test_dd_nunca_menor_que_frontera():
    print("\n=== 2. dd MTM >= dd_exit_only en datos reales del catálogo ===")
    from engine import load_universe
    data = load_universe(("SPY", "QQQ"))
    for name, spec in list(__import__("bb_extra2").BB_CATALOG.items()):
        buy, ex = make_fns(spec)(data["SPY"])
        r = run_bb_kind(data["SPY"], buy, ex)
        assert r["dd"] >= r["dd_exit_only"] - 1e-9, (name, r["dd"], r["dd_exit_only"])
    print(f"  [OK] {len(__import__('bb_extra2').BB_CATALOG)} specs del catálogo cumplen dd_mtm >= dd_frontera")


def test_daily_equity_consistente_con_motor():
    print("\n=== 3. daily_equity coincide con engine._mtm_drawdown ===")
    from engine import load_universe
    data = load_universe(("SPY",))
    rows = data["SPY"]
    buy, ex = make_fns(__import__("bb_extra2").BB_CATALOG["ibs_buy02_exit08_notrend"])(rows)
    r = run_bb_kind(rows, buy, ex)
    trades = r["trades"]
    assert trades, "se esperaban trades"
    dd_motor, eq_motor = _mtm_drawdown(rows, trades, 1, COMMISSION)
    curve = daily_equity(rows, trades)
    # El patrimonio final de la curva debe coincidir con el del motor.
    assert abs(curve[-1] - eq_motor) < 1e-9, (curve[-1], eq_motor)
    # Y el dd máximo implícito en la curva debe coincidir con el del motor.
    peak = 1.0
    dd_curve = 0.0
    for v in curve:
        peak = max(peak, v)
        dd_curve = max(dd_curve, 100 * (1 - v / peak))
    assert abs(round(dd_curve, 6) - round(dd_motor, 6)) < 1e-6, (dd_curve, dd_motor)
    print(f"  [OK] eq_final={curve[-1]:.6f} == motor {eq_motor:.6f}; dd curva={dd_curve:.4f}% == motor {dd_motor:.4f}%")


def test_barras_planas_constantes():
    print("\n=== 4. fuera de posición la equity es constante ===")
    rows = synthetic([(f"2020-01-{i+1:02d}", 100.0, 101.0, 99.0, 100.0) for i in range(40)])
    # Un solo trade: entra en la barra 30 (open de la 31), sale en la 35.
    buy = lambda i: i == 30
    exit_fn = lambda j, closes: j >= 35
    r = run_bb_kind(rows, buy, exit_fn)
    curve = daily_equity(rows, r["trades"])
    t = r["trades"][0]
    # Antes de la entrada: plano en 1.0
    assert all(abs(curve[i] - 1.0) < 1e-12 for i in range(t["entry_i"])), "pre-entrada debe ser 1.0"
    # Después de la salida: constante
    tail = curve[t["exit_i"] + 1:]
    assert all(abs(v - tail[0]) < 1e-12 for v in tail), "post-salida debe ser constante"
    print(f"  [OK] pre-entrada plana; post-salida constante en {tail[0]:.6f}")


if __name__ == "__main__":
    test_mtm_detecta_caida_intra_trade()
    test_convencion_es_al_cierre()
    test_dd_nunca_menor_que_frontera()
    test_daily_equity_consistente_con_motor()
    test_barras_planas_constantes()
    print("\nTODOS LOS TESTS DE BB MTM PASAN")