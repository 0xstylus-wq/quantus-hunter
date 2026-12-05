#!/usr/bin/env python3
"""Walk-forward rodante POST-FIX sobre el top-10 de loteB (audit 2026-12-04).

Reproduce EXACTAMENTE el protocolo de hunting/walkforward.py:
  W1 test 2011-2015 | W2 test 2016-2020 | W3 test 2021-2026 (ventanas puras de test,
  params fijos — mismo modo 'fixed' del walkforward viejo).

VALIDACION INDEPENDIENTE: cada spec se re-ejecuta desde cero con engine.run_strategy /
bb_extra2.make_fns+run_bb_kind sobre las ventanas; nada se toma del agg del bundle.
Como control, la corrida full-sample (2000-2026) debe reproducir el agg del bundle
(si no coincide, el runner o los datos cambiaron y hay que investigarlo).

Convencion leaderboard: net_geo = media geometrica entre simbolos de ret_net;
comision 5 bps/lado (engine.COMMISSION); dd = max dd por simbolo.
"""
import json, os, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # hunting/
sys.path.insert(0, BASE)
from engine import load_universe, run_strategy          # noqa: E402
from bb_extra2 import make_fns as make_bb2_fns, run_bb_kind  # noqa: E402

ALL4 = ["SPY", "QQQ", "DIA", "IWM"]
WINDOWS = [
    ("W1 2011-2015", 2011, 2015),
    ("W2 2016-2020", 2016, 2020),
    ("W3 2021-2026", 2021, 2026),
]

# ------------------------------------------------------------------ specs ----
# Las 5 clave (reconstruidas de cache/queue.json / catalog.py — fuente canonica):
KEY_SPECS = {
    "web:spec::Cutler RSI3-10 QQQ exit sma5": dict(
        universe=["QQQ"], filter=None,
        setup={"kind": "rsi_dip", "n": 3, "level": 10, "rsi_kind": "cutler"},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "willr5_90_exit_sma5": dict(
        kind_bb2=dict(bb_kind="willr", buy_above=90, exit_sma=5, trend=False, willr_n=5)),
    "golden_cross_200x50_in": dict(
        universe=ALL4, filter=None,
        setup={"kind": "golden_cross", "n": 50, "slow": 200},
        entry="next_open", exit={"kind": "death_cross"}, sl=None, leverage=1),
    "web:spec::dip_2down_nosl_all4": dict(
        universe=ALL4, filter=None, setup={"kind": "lower_closes", "k": 2},
        entry="next_open", exit={"kind": "above_sma", "n": 8}, sl=None),
    "bb20_2_trend_exit_upper": dict(
        kind_bb2=dict(bb_kind="bollinger", k_buy=2.0, k_exit=2.0, trend=True)),
}

# El resto del top-10 (para completitud): specs de queue.json / catalog.py:
REST_SPECS = {
    "web:spec::WilliamsR5 QQQ low-close exit sma5": dict(  # proxy lowest_close (pre-fix)
        universe=["QQQ"], filter=None, setup={"kind": "lowest_close", "n": 5},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "ibs_buy02_exit08_notrend": dict(
        kind_bb2=dict(bb_kind="ibs", buy_below=0.2, exit_above=0.8, trend=False)),
    "web:spec::rsi2_lvl15_tp8_sl3_hold30": dict(
        universe=ALL4, filter=None, setup={"kind": "rsi_dip", "n": 2, "level": 15},
        entry="next_open", exit={"kind": "tp_sl", "tp_pct": 8, "max_hold_days": 30},
        sl={"mode": "pct", "v": 3}),
    "web:spec::cutler_all4_exitsma5": dict(
        universe=ALL4, filter=None,
        setup={"kind": "rsi_dip", "n": 3, "level": 10, "rsi_kind": "cutler"},
        entry="next_open", exit={"kind": "above_sma", "n": 5}, sl=None),
    "web:spec::rsi2_tp6_sl3_lvl20": dict(
        universe=ALL4, filter=None, setup={"kind": "rsi_dip", "n": 2, "level": 20},
        entry="next_open", exit={"kind": "tp_sl", "tp_pct": 6, "max_hold_days": 20},
        sl={"mode": "pct", "v": 3}),
}

# ------------------------------------------------------------- runners -------


def slice_by_year(rows, y0, y1):
    return [r for r in rows if y0 <= int(r["date"][:4]) <= y1]


def window_data(data, y0, y1):
    return {s: slice_by_year(v, y0, y1) for s, v in data.items()}


def run_engine_spec(spec, wdata):
    """engine.run_strategy -> per_sym dict estilo leaderboard."""
    return run_strategy(spec, wdata)  # comision default 5bps


def run_bb2_spec(spec, wdata):
    """bb_extra2 (IBS/Williams/Bollinger) sobre los 4 ETFs; fees = engine.COMMISSION."""
    out = {}
    bspec = spec["kind_bb2"]
    for sym in ALL4:
        rows = wdata.get(sym)
        if not rows or len(rows) < 60:
            continue
        buy, ex = make_bb2_fns(bspec)(rows)
        r = run_bb_kind(rows, buy, ex)
        out[sym] = dict(n=r["n"], wr=r["wr"], ret_net=r["net"], dd=r["dd"])
    return out


def dispatch(spec, wdata):
    if "kind_bb2" in spec:
        return run_bb2_spec(spec, wdata)
    return run_engine_spec(spec, wdata)


def agg(per_sym):
    """Convencion leaderboard (walkforward.agg / run_all.summarize)."""
    tot_n = sum(m["n"] for m in per_sym.values())
    if not tot_n or not per_sym:
        return dict(n=0, wr=None, net_geo=None, dd=None)
    wr = sum((m["wr"] or 0) * m["n"] for m in per_sym.values()) / tot_n
    prod = 1.0
    for m in per_sym.values():
        prod *= (1 + m["ret_net"] / 100.0)
    geo = (prod ** (1.0 / len(per_sym)) - 1) * 100
    return dict(n=tot_n, wr=round(wr, 1), net_geo=round(geo, 1),
                dd=round(max(m["dd"] for m in per_sym.values()), 1))


def bh_stats(data, y0, y1):
    """B&H por simbolo en la ventana: geo total (last/first-1) + max drawdown diario."""
    out = {}
    vals = []
    for sym in ALL4:
        rows = slice_by_year(data.get(sym, []), y0, y1)
        if len(rows) < 2:
            continue
        closes = [r["c"] for r in rows]
        tot = (closes[-1] / closes[0] - 1) * 100
        peak, dd = closes[0], 0.0
        for c in closes:
            peak = max(peak, c)
            dd = max(dd, (peak - c) / peak * 100)
        out[sym] = dict(total=round(tot, 1), dd=round(dd, 1))
        vals.append(tot)
    prod = 1.0
    for v in vals:
        prod *= (1 + v / 100)
    geo = round((prod ** (1.0 / len(vals)) - 1) * 100, 1)
    return dict(geo=geo, per_sym=out, max_dd=round(max(v["dd"] for v in out.values()), 1))


def verdict(net_geo_list):
    """Reglas del protocolo de auditoria (definidas explicitamente, sin zonas grises):
      ESTABLE  : las 3 ventanas > 0 Y la peor >= +20%.
      DEGRADADA: todas positivas pero alguna ventana < +20% (edge real que se apaga),
                 o una ventana <= 0 con el resto claramente positivo.
      COLAPSO  : dos o mas ventanas <= 0, o cualquier ventana <= -15%, o dispersion
                 extrema (peor vs mejor difiere > 60 pts) — senal dominada por una regime."""
    vs = net_geo_list
    if any(v is None for v in vs):
        return "SIN DATOS"
    if all(v > 0 for v in vs) and min(vs) >= 20.0:
        return "ESTABLE"
    neg = [v for v in vs if v <= 0]
    pos = [v for v in vs if v > 0]
    if len(neg) >= 2 or min(vs) <= -15.0 or (max(vs) - min(vs)) > 60.0:
        return "COLAPSO"
    #positiva en las 3 pero alguna < +20, o una ventana floja/<=0 aislada
    if pos and not neg:
        return "DEGRADADA"
    if len(neg) == 1 and max(pos) > 0:
        return "COLAPSO" if min(vs) <= -15.0 else "DEGRADADA"
    return "DEGRADADA"


# ------------------------------------------------------------------ main ------
def main():
    data = load_universe()
    bundle = json.load(open(os.path.join(BASE, "cache/audit_bundles_v2/loteB_top10.json")))

    results = {"protocol": [dict(w=w, test=f"{t0}-{t1}") for w, t0, t1 in WINDOWS],
               "bh": {w: bh_stats(data, t0, t1) for w, t0, t1 in WINDOWS},
               "strategies": {}, "bundle_check": {}}

    print("B&H por ventana (geo 4 ETFs / dd max):")
    for w, b in results["bh"].items():
        print(f"  {w}: geo={b['geo']:+.1f}%  dd_max={b['max_dd']}%  per_sym=" +
              " ".join(f"{s}:{v['total']:+.0f}/dd{v['dd']}" for s, v in b["per_sym"].items()))

    all_specs = {**KEY_SPECS, **REST_SPECS}
    order = list(bundle.keys())  # orden del bundle (top-10)

    for name in order:
        spec = all_specs.get(name)
        if spec is None:
            print(f"!! sin spec para {name}")
            continue
        bmeta = bundle[name]
        entry = {"kind": "key" if name in KEY_SPECS else "rest", "windows": {}, "full_check": {}}

        # --- control full-sample vs agg del bundle ---
        fs = dispatch(spec, data)
        a_fs = agg(fs)
        b_agg = bmeta.get("agg") or {}
        entry["full_check"] = dict(
            recomputed=a_fs,
            bundle=dict(n=b_agg.get("n"), net_geo=b_agg.get("ret_net"), dd=b_agg.get("dd")),
            match_n=(a_fs["n"] == b_agg.get("n")))
        print(f"\n{name}  [full-sample: recalculado n={a_fs['n']} net={a_fs['net_geo']} "
              f"vs bundle n={b_agg.get('n')} ret_net={b_agg.get('ret_net')}]")

        # --- ventanas walk-forward (params fijos) ---
        for wname, t0, t1 in WINDOWS:
            per = dispatch(spec, window_data(data, t0, t1))
            a = agg(per)
            entry["windows"][wname] = a
            print(f"  {wname}: n={a['n']:4d} wr={a['wr']} net_geo={a['net_geo']} dd={a['dd']}")

        vs = [entry["windows"][w]["net_geo"] for w, _, _ in WINDOWS]
        entry["verdict"] = verdict(vs)
        results["strategies"][name] = entry

    # --- chequeo extra: censuras de fin-de-ventana (trades OPEN al ultimo dia de test) ---
    for name in order:
        spec = all_specs.get(name)
        if spec is None or "kind_bb2" in spec:
            continue  # solo engine specs exponen reason=='OPEN'
        cens = {}
        for wname, t0, t1 in WINDOWS:
            from engine import run_trades_detailed
            per, _ = run_trades_detailed(spec, window_data(data, t0, t1))
            n_open = sum(1 for ts_ in per.values() for t in ts_ if t["reason"] == "OPEN")
            cens[wname] = n_open
        results["strategies"][name]["censored_open_trades"] = cens

    out = os.path.join(BASE, "cache/walkforward_postfix_results.json")
    json.dump(results, open(out + ".tmp", "w"), indent=1)
    os.replace(out + ".tmp", out)
    print(f"\nescrito {out}")


if __name__ == "__main__":
    main()
