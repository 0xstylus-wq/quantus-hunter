#!/usr/bin/env python3
"""Tests de regresion para los 3 fixes P0 de la auditoria 2026-12-05.

Cada test falla si el bug correspondiente reintroduce. Sin estos tests, los fixes
podrian revertirse silenciosamente (el suite anterior no cubria ninguno de los 3).

P0-1: drawdown mark-to-market diario (antes solo en fronteras de trade)
P0-5: look-ahead en exit death_cross (detectaba con cierre de j, ejecutaba al open de j)
P0-6: join por firma md5 en mine_validate (antes por nombre ambiguo: 5.400 nombres / 188.672 specs)

Uso: python3 test_auditoria_p0.py
"""
import json, os, sys, hashlib

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

_fails = []


def check(name, cond, detalle=""):
    tag = "OK " if cond else "FAIL"
    print(f"  [{tag}] {name}" + (f" — {detalle}" if detalle and not cond else ""))
    if not cond:
        _fails.append(name)


# ---------------------------------------------------------------- P0-1: MTM drawdown
def test_mtm_drawdown():
    """El dd debe reflejar caídas intra-trade, no solo las de cierre."""
    import engine
    print("\n=== P0-1. Drawdown mark-to-market diario ===")

    # Caso sintético controlado: una posición que baja 50% y luego recupera a +10%.
    # Exit-only dd = 0 (nunca cerró en pérdida). MTM dd debe ser ~50%.
    rows = [
        {"date": "2020-01-01", "o": 100.0, "h": 100.0, "l": 100.0, "c": 100.0},
        {"date": "2020-01-02", "o": 100.0, "h": 100.0, "l": 50.0,  "c": 50.0},   # -50%
        {"date": "2020-01-03", "o": 50.0,  "h": 60.0,  "l": 50.0,  "c": 60.0},
        {"date": "2020-01-04", "o": 60.0,  "h": 110.0, "l": 60.0,  "c": 110.0},  # +10% vs entrada
    ]
    trades = [{
        "entry": "2020-01-01", "exit": "2020-01-04", "reason": "TP",
        "entry_i": 0, "exit_i": 3, "px_in": 100.0, "px_out": 110.0,
        "gross": 10.0, "net": 9.9,
    }]
    dd_mtm, eq = engine._mtm_drawdown(rows, trades)

    # exit-only habría dado ~0%; MTM debe capturar la caída al 50%
    check("MTM captura caida intra-trade (dd >= 45%)", dd_mtm >= 45.0, f"dd={dd_mtm:.2f}%")
    check("MTM no colapsa a ~0 como el exit-only", dd_mtm > 10.0, f"dd={dd_mtm:.2f}%")

    # Invariante: con posición plana (sin caídas) el dd debe ser ~0
    rows_flat = [
        {"date": "2020-01-01", "o": 100.0, "h": 101.0, "l": 99.0, "c": 100.0},
        {"date": "2020-01-02", "o": 100.0, "h": 102.0, "l": 100.0, "c": 101.0},
    ]
    trades_flat = [{"entry_i": 0, "exit_i": 1, "px_in": 100.0, "px_out": 101.0,
                    "gross": 1.0, "net": 1.0}]
    dd_flat, _ = engine._mtm_drawdown(rows_flat, trades_flat)
    check("dd ~0 cuando no hay caida intra-trade", dd_flat < 1.0, f"dd={dd_flat:.2f}%")

    # Invariante estructural: MTM >= exit-only SIEMPRE (MTM tiene más información)
    rows_flat[-1]['c'] = 80
    loss = dict(entry_i=1, exit_i=1, px_in=100, px_out=80, net=-20)
    dd, equity = engine._mtm_drawdown(rows_flat, [loss])
    check("stop en última rueda", abs(dd - 20) < 1e-9 and equity == .8)


# ---------------------------------------------------------------- P0-5: death_cross look-ahead
def test_death_cross_no_lookahead():
    """La señal de death_cross debe ser determinable ANTES del open de la vela de ejecución."""
    import engine
    print("\n=== P0-5. Sin look-ahead en exit death_cross ===")

    data = engine.load_universe()
    spec = {"name": "gc_test", "universe": ["SPY"], "filter": None,
            "setup": {"kind": "golden_cross", "n": 20, "slow": 100},
            "entry": "next_open", "exit": {"kind": "death_cross"},
            "sl": None, "leverage": 1}
    per, _ = engine.run_trades_detailed(spec, data, commission=0.0)
    rows = data["SPY"]
    closes = [r["c"] for r in rows]
    fast = engine.sma(closes, 20)
    slow = engine.sma(closes, 100)

    exits = [t for t in per.get("SPY", []) if t["reason"] == "EXIT"]
    check("golden_cross genera salidas EXIT (no vacio)", len(exits) > 0, f"n={len(exits)}")

    # Cada salida debe poder determinarse solo con información hasta j-1 (antes del open de j).
    lookahead = 0
    for t in exits:
        j = t["exit_i"]
        if None in (fast[j - 1], slow[j - 1], fast[j - 2], slow[j - 2]):
            continue
        determinable_antes = (fast[j - 1] <= slow[j - 1]) and (fast[j - 2] > slow[j - 2])
        if not determinable_antes:
            lookahead += 1
    check("0 salidas usan info de la vela de ejecucion", lookahead == 0, f"{lookahead}/{len(exits)} con look-ahead")

    # Contraste: above_sma/below_sma ya usaban j-1 (eran correctas). Verificar que siguen siendolo.
    spec2 = dict(spec)
    spec2["exit"] = {"kind": "above_sma", "n": 5}
    per2, _ = engine.run_trades_detailed(spec2, data, commission=0.0)
    sma5 = engine.sma(closes, 5)
    bad2 = 0
    for t in [x for x in per2.get("SPY", []) if x["reason"] == "EXIT"]:
        j = t["exit_i"]
        if sma5[j - 1] is None:
            continue
        if not (closes[j - 1] > sma5[j - 1]):
            bad2 += 1
    check("above_sma mantiene convencion correcta (j-1)", bad2 == 0, f"{bad2} anomalías")


# ---------------------------------------------------------------- P0-6: join por firma
def test_join_por_firma():
    """mine_validate debe resolver la spec EXACTA de cada superviviente, no la última colisión."""
    print("\n=== P0-6. Join por firma md5 (no por nombre ambiguo) ===")

    from mine_specs import build_specs, signature
    from mine_validate import resolve_specs
    first, second = build_specs()[:2]
    second = dict(second, name=first["name"])
    lookup = resolve_specs([first, second])
    check("misma etiqueta, dos reglas", len(lookup) == 2)
    check("firma recupera primera regla", lookup[signature(first)] == first)
    check("firma recupera segunda regla", lookup[signature(second)] == second)


def main():
    test_mtm_drawdown()
    test_death_cross_no_lookahead()
    test_join_por_firma()
    print()
    if _fails:
        print(f"FALLARON {len(_fails)} tests: {_fails}")
        sys.exit(1)
    print("TODOS LOS TESTS DE AUDITORIA PASAN")


if __name__ == "__main__":
    main()
