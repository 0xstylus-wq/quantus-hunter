#!/usr/bin/env python3
"""Generador EXHAUSTIVO de specs para mining masivo (2026-12-04).

Objetivo: cubrir el espacio combinatorio completo de setups x parametros x exits x filtros
sobre los 4 ETFs, en modo LONG y SHORT por separado, con leverage fijo. La idea es que el
filtro estadistico posterior (deflated sharpe / bootstrap) se encargue del ruido — nosotros
generamos AMPLIO y sin sesgo de seleccion previa.

Diseno anti-fallo (lo importante es NO fallar en el diseno):
  - Cada spec lleva su 'fam' (familia) y 'params' explicitos para trazabilidad.
  - Los setups que el engine NO soporta nativamente (Bollinger, Williams %R, CMO, IBS multi-dia)
    se marcan con kind_bb2 y se corren por el runner de bb_extra2 (no por engine.run_strategy).
  - SHORT: el engine actual es long-only. Para shorts generamos specs espejo con setup invertido
    y las marcamos side='short'; el runner las ejecuta con un loop short dedicado (mine_short.py)
    para NO tocar el engine long existente (evitar regresiones).
  - Leverage: se guarda en la spec pero el mining base corre x1; el apalancamiento se aplica
    post-hoc lineal sobre los retornos (aproximation documentada, no compounding intradia).

Uso: python3 mine_specs.py [--out cache/mine_specs.json] [--side long|short|both]
"""
import hashlib
import json, os, sys, itertools

BASE = os.path.dirname(os.path.abspath(__file__))
UNIVERSE = ["SPY", "QQQ", "DIA", "IWM"]


# ---------------------------------------------------------------------------
# Ejes del espacio combinatorio (parametrizados, sin valores "preferidos")
# ---------------------------------------------------------------------------

# Setups long nativos del engine. Cada entrada: (nombre_fam, generador_de_specs)
def setups_long():
    """Devuelve lista de (fam, setup_dict, nota). El resto del spec se completa afuera."""
    out = []

    # 1) lower_closes: k cierres decrecientes consecutivos (compra caida)
    for k in (2, 3, 4, 5):
        out.append(("lower_closes", {"kind": "lower_closes", "k": k}, f"lc{k}"))

    # 2) rsi_dip: RSI < level. n del RSI x kind x level.
    for n in (2, 3, 4, 7, 14):
        for kind in ("wilder", "cutler"):
            for level in (5, 10, 15, 20, 25, 30):
                out.append(("rsi_dip", {"kind": "rsi_dip", "n": n, "level": level, "rsi_kind": kind},
                            f"rsi{n}{kind[:2]}L{level}"))

    # 3) lowest_close: cierre en el minimo de los ultimos n (buy-weakness)
    for n in (3, 5, 10, 15, 20):
        out.append(("lowest_close", {"kind": "lowest_close", "n": n}, f"lc_min{n}"))

    # 4) range_position / IBS multi-dia: cierre pegado al minimo del rango n-dias
    for n in (1, 3, 5, 10):
        for bb in (0.1, 0.2, 0.3):
            out.append(("range_position", {"kind": "range_position", "n": n, "buy_below": bb},
                        f"ibs{n}_{bb}"))

    # 5) gap_down: apertura X% bajo cierre anterior
    for pct in (0.5, 1.0, 1.5, 2.0, 3.0):
        out.append(("gap_down", {"kind": "gap_down", "pct": pct}, f"gap{pct}"))

    # 6) close_below_sma: compra caida debajo de SMA(n) (filtro-regimen invertido como setup)
    for n in (10, 20, 50):
        out.append(("close_below_sma", {"kind": "close_below_sma", "n": n}, f"cbs{n}"))

    # 7) golden_cross: cruce SMA rapida/lenta (timing de regimen)
    for fast in (10, 20, 50):
        for slow in (50, 100, 200):
            if fast < slow:
                out.append(("golden_cross", {"kind": "golden_cross", "n": fast, "slow": slow},
                            f"gc{fast}x{slow}"))

    return out


# Setups SHORT espejo. El engine no los soporta; el runner short (mine_short.py) los ejecuta.
def setups_short():
    out = []
    # higher_closes: k cierres crecientes (short en sobrecompra) — ya existe kind en engine pero long-only
    for k in (2, 3, 4, 5):
        out.append(("higher_closes", {"kind": "higher_closes", "k": k}, f"hc{k}"))
    # rsi_overbought: RSI > level (short)
    for n in (2, 3, 14):
        for kind in ("wilder", "cutler"):
            for level in (70, 75, 80, 90, 95):
                out.append(("rsi_ob", {"kind": "rsi_dip", "n": n, "level": level, "rsi_kind": kind},
                            f"rsiOB{n}{kind[:2]}L{level}"))
    # highest_close: cierre en maximo de los ultimos n (short)
    for n in (3, 5, 10, 15):
        out.append(("highest_close", {"kind": "lowest_close", "n": n}, f"hc_min{n}"))
    return out


# Filtros de regimen (se aplican ANTES del setup)
def filters():
    f = [None]
    for n in (50, 100, 200):
        f.append({"kind": "sma", "n": n})          # close > SMA(n): solo en tendencia alcista
    return f


# Exits: cubrimos las familias del engine + variantes de parametro
def exits():
    out = []
    # above_sma / below_sma con distintas ventanas
    for n in (3, 5, 10, 20, 50):
        out.append(("above_sma", {"kind": "above_sma", "n": n}))
        out.append(("below_sma", {"kind": "below_sma", "n": n}))
    # max_hold: cerrar a las N velas
    for d in (1, 3, 5, 10, 20, 60):
        out.append(("max_hold", {"kind": "max_hold", "days": d}))
    # tp_sl con grilla de tp y max_hold opcional
    for tp in (2.0, 4.0, 6.0, 8.0):
        out.append(("tp_sl", {"kind": "tp_sl", "tp_pct": tp}))
        for mh in (10, 20, 30):
            out.append(("tp_sl_h", {"kind": "tp_sl", "tp_pct": tp, "max_hold_days": mh}))
    # death_cross solo tiene sentido con golden_cross; se agrega condicionalmente afuera
    return out


# Stop loss: None o grilla (el mining base corre sin SL; el SL se barre en una segunda pasada)
def stops():
    s = [None]
    for mode, vals in (("pct", (1.0, 2.0, 3.0, 5.0)),
                       ("vol14", (1.0, 2.0, 3.0)),
                       ("atr14", (1.0, 2.0, 3.0))):
        for v in vals:
            s.append({"mode": mode, "v" if mode == "pct" else "mult": v})
    return s


# ---------------------------------------------------------------------------
# Generacion del espacio completo
# ---------------------------------------------------------------------------

def build_specs(side="long", universe=None, include_sl=True):
    """Genera la lista completa de specs. side='long'|'short'."""
    universe = universe or UNIVERSE
    specs = []
    setups = setups_long() if side == "long" else setups_short()
    exs = exits()
    flts = filters()
    sls = stops() if include_sl else [None]

    for (fam, setup, stag) in setups:
        # death_cross solo aplica como exit de golden_cross
        valid_exs = [e for e in exs if not (e[0] == "death_cross")]
        if fam == "golden_cross":
            valid_exs = valid_exs + [("death_cross", {"kind": "death_cross"})]
        for (efam, ex) in valid_exs:
            # coherencia semantica minima para no generar specs absurdas:
            # - golden_cross sale por death_cross o max_hold largo (no above_sma corto que corta el trend)
            if fam == "golden_cross" and efam in ("above_sma",):
                continue
            for flt in flts:
                for sl in sls:
                    spec = {
                        "name": f"{side}:{stag}:{efam}:{'F' + str(flt['n']) if flt else 'nof'}:{'SL' if sl else 'nosl'}",
                        "fam": fam, "setup_tag": stag, "exit_fam": efam,
                        "universe": list(universe),
                        "filter": flt,
                        "setup": dict(setup),
                        "entry": "next_open",
                        "exit": dict(ex),
                        "sl": sl,
                        "leverage": 1,
                        "side": side,
                    }
                    specs.append(spec)
    return specs


def signature(spec):
    fields = ("universe", "filter", "setup", "exit", "sl", "side")
    # Preserve historic IDs for default next-open 1x configurations.
    payload = {k: spec[k] for k in fields}
    if spec.get("entry", "next_open") != "next_open" or spec.get("leverage", 1) != 1:
        payload.update(entry=spec.get("entry", "next_open"), leverage=spec.get("leverage", 1))
    return hashlib.md5(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:12]


def main():
    out_path = os.path.join(BASE, "cache", "mine_specs.json")
    side = "both"
    if "--side" in sys.argv:
        side = sys.argv[sys.argv.index("--side") + 1]
    if "--out" in sys.argv:
        out_path = sys.argv[sys.argv.index("--out") + 1]

    all_specs = []
    sides = ["long", "short"] if side == "both" else [side]
    for s in sides:
        sp = build_specs(side=s)
        print(f"side={s}: {len(sp)} specs")
        all_specs.extend(sp)

    # dedup por firma (universe+filter+setup+exit+sl+side) para no repetir identicas
    seen = {}
    uniq = []
    for sp in all_specs:
        key = json.dumps({k: sp[k] for k in ("universe", "filter", "setup", "exit", "sl", "side")}, sort_keys=True)
        if key not in seen:
            seen[key] = True
            uniq.append(sp)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(uniq, f)
    print(f"\nTOTAL specs unicas: {len(uniq)} -> {out_path}")

    # desglose por familia para verificacion de cobertura
    from collections import Counter
    fams = Counter(sp["fam"] for sp in uniq)
    print("\ndesglose por familia:")
    for fam, n in sorted(fams.items()):
        print(f"  {fam}: {n}")


if __name__ == "__main__":
    main()