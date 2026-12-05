#!/usr/bin/env python3
"""Re-evaluación integral post-merge de los PRs #2/#3/#4 (2026-12-05).

Recalcula con el motor corregido (ejecución causal, drawdown MTM diario P0-1,
join por firma md5 P0-6, PnL short correcto P0-7) y los datos canónicos
versionados (data/snapshots/HASH) todas las conclusiones publicadas:

  A. Top-10 walk-forward postfix — specs reconstruidas en cache/walkforward_postfix.py
     vs veredictos publicados en cache/walkforward_postfix_results.json + LEADERBOARD.md
  B. 126 supervivientes DSR (cache/mine_filtered.json) — re-corridos por firma,
     dd de frontera de trade vs MTM diario (recomendación #1 de la auditoría)
  C. dual_momentum — runner nuevo sobre lab.portfolio.simulate vs tabla publicada
  D. vol_target — runner dedicado sin cambios (chequeo de estabilidad) vs publicado
  E. Pilotos ronda 2 — artefactos congelados en research/results/ (réplica vs publicación)
  F. Extras del loteA con spec explícita (_all4_sl3_tp6, r90_exit_sma10, ...)

No toca ningún artefacto publicado: escribe cache/reeval_2026-12-05.json y
REEVALUACION_2026-12-05.md. Los runners bb_extra/bb_extra2 NO fueron migrados a MTM
por los PRs — sus filas se reportan con la convención vieja de dd y se marcan.

Uso: python3 reevaluar.py
"""
import importlib.util
import json
import os
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

import engine
from lab.market import verify as verify_snapshot
from mine_specs import signature as firma_spec

UNIVERSE10 = ("SPY", "QQQ", "DIA", "IWM", "EFA", "EEM", "IEF", "TLT", "GLD", "VNQ")
ALL4 = ["SPY", "QQQ", "DIA", "IWM"]
OUT_JSON = BASE / "cache" / "reeval_2026-12-05.json"
OUT_MD = BASE / "REEVALUACION_2026-12-05.md"


# ------------------------------------------------------------------ datos ----
def canonical_snapshot():
    """Último snapshot verificado byte-a-byte (método nuevo de datos)."""
    root = BASE / "data" / "snapshots"
    best = None
    for p in sorted(root.iterdir()):
        if not p.is_dir():
            continue
        try:
            m = verify_snapshot(p)
        except ValueError as e:
            print(f"  snapshot INVÁLIDO {p.name[:16]}: {e}")
            continue
        if best is None or m["through"] > best[1]["through"]:
            best = (p, m)
    if best is None:
        raise SystemExit("No hay snapshots verificables en data/snapshots/")
    return best


def load_data(snap):
    return {s: engine.load_csv(snap / f"{s}.csv") for s in UNIVERSE10}


def years_of(data, syms=ALL4):
    series = [data[s] for s in syms if s in data]
    first = max(rows[0]["date"] for rows in series)
    last = min(rows[-1]["date"] for rows in series)
    d0 = date.fromisoformat(first)
    d1 = date.fromisoformat(last)
    return (d1 - d0).days / 365.25


def agg(per_sym):
    """Convención leaderboard (idéntica a walkforward_postfix.agg)."""
    tot_n = sum(m["n"] for m in per_sym.values())
    if not tot_n or not per_sym:
        return dict(n=0, wr=None, net_geo=None, dd=None)
    wr = sum((m["wr"] or 0) * m["n"] for m in per_sym.values()) / tot_n
    prod = 1.0
    for m in per_sym.values():
        prod *= (1 + m["ret_net"] / 100.0)
    geo = (prod ** (1.0 / len(per_sym)) - 1) * 100
    return dict(n=tot_n, wr=round(wr, 1), net_geo=round(geo, 1), dd=round(max(m["dd"] for m in per_sym.values()), 1))


def agg_old(per_sym):
    """Re-agrega métricas VIEJAS almacenadas (misma fórmula) para comparar."""
    tot_n = sum(m["n"] for m in per_sym.values())
    if not tot_n:
        return dict(n=0, net_geo=None, dd=None)
    prod = 1.0
    for m in per_sym.values():
        prod *= (1 + m["ret_net"] / 100.0)
    geo = (prod ** (1.0 / len(per_sym)) - 1) * 100
    return dict(n=tot_n, net_geo=round(geo, 1), dd=round(max(m["dd"] for m in per_sym.values()), 2))


def cagr_of(net_geo, years):
    if net_geo is None or years <= 0:
        return None
    return ((1 + net_geo / 100.0) ** (1.0 / years) - 1) * 100


# ------------------------------------------------------- harness WF postfix --
def load_wfpostfix():
    path = BASE / "cache" / "walkforward_postfix.py"
    spec = importlib.util.spec_from_file_location("wfpostfix", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # solo define; main() está guardado
    return mod


# ------------------------------------------------------------------ partes ----
def part_a(wfp, data):
    """A. Top-10 del leaderboard: full-sample + walk-forward con motor corregido."""
    bundle = json.loads((BASE / "cache/audit_bundles_v2/loteB_top10.json").read_text())
    published = json.loads((BASE / "cache/walkforward_postfix_results.json").read_text())
    all_specs = {**wfp.KEY_SPECS, **wfp.REST_SPECS}
    out = {}
    for name in bundle:
        spec = all_specs.get(name)
        if spec is None:
            out[name] = dict(error="sin spec reconstruida")
            continue
        entry = {"kind_bb2": "kind_bb2" in spec}
        fs = wfp.dispatch(spec, data)
        entry["full_new"] = wfp.agg(fs)
        pub_full = published.get("strategies", {}).get(name, {}).get("full_check", {}).get("recomputed")
        entry["full_pub"] = pub_full
        wins = {}
        for wname, t0, t1 in wfp.WINDOWS:
            per = wfp.dispatch(spec, wfp.window_data(data, t0, t1))
            wins[wname] = wfp.agg(per)
        entry["windows_new"] = wins
        pub = published.get("strategies", {}).get(name, {})
        entry["windows_pub"] = pub.get("windows")
        vs = [wins[w]["net_geo"] for w, _, _ in wfp.WINDOWS]
        entry["verdict_new"] = wfp.verdict(vs)
        entry["verdict_pub"] = pub.get("verdict")
        out[name] = entry
        print(f"  A: {name[:48]:48s} verdict {entry['verdict_pub']} -> {entry['verdict_new']}")
    return out


def part_b(data, years):
    """B. 126 supervivientes DSR re-corridos por firma (fix P0-6) con dd MTM (P0-1)."""
    filt = json.loads((BASE / "cache/mine_filtered.json").read_text())
    specs_by_firma = {firma_spec(s): s for s in json.loads((BASE / "cache/mine_specs.json").read_text())}
    out = []
    sin_spec = 0
    for surv in filt["supervivientes"]:
        firma = surv.get("firma")
        spec = specs_by_firma.get(firma) if firma else None
        row = {"name": surv["name"], "firma": firma, "fam": surv.get("fam")}
        if spec is None:
            sin_spec += 1
            row["error"] = "sin spec por firma"
            out.append(row)
            continue
        row["universe"] = spec.get("universe")
        old = agg_old(surv.get("per_sym", {}))
        per_new = engine.run_strategy(spec, data)
        new = agg(per_new)
        # dd de frontera (convención vieja) recalculado sobre los trades nuevos:
        dd_exit_new = max(m.get("dd_exit_only", 0.0) for m in per_new.values()) if per_new else None
        cagr_old = cagr_of(old["net_geo"], years)
        cagr_new = cagr_of(new["net_geo"], years)
        row.update(
            old=old, new=new, dd_exit_only_new=round(dd_exit_new, 2) if dd_exit_new is not None else None,
            calmar_old=round(cagr_old / old["dd"], 2) if cagr_old and old.get("dd") else None,
            calmar_new_mtm=round(cagr_new / new["dd"], 3) if cagr_new and new.get("dd") else None,
            open_pos=any(m.get("open_pos") for m in per_new.values()),
        )
        out.append(row)
    ok = [r for r in out if "new" in r]
    summary = {
        "total": len(out), "sin_spec": sin_spec, "recomputed": len(ok),
        "dd_mtm_medio": round(sum(r["new"]["dd"] for r in ok) / len(ok), 1) if ok else None,
        "dd_frontera_medio": round(sum(r["old"]["dd"] for r in ok) / len(ok), 2) if ok else None,
        "calmar_new_mtm_max": max((r["calmar_new_mtm"] or 0) for r in ok) if ok else None,
        "calmar_n_lt_2": sum(1 for r in ok if (r["calmar_new_mtm"] or 99) < 2),
        "calmar_old_max": max((r["calmar_old"] or 0) for r in ok if r.get("calmar_old")) if ok else None,
    }
    # ranking viejo vs nuevo por net_geo
    by_old = sorted(ok, key=lambda r: -(r["old"]["net_geo"] or -1e9))
    by_new = sorted(ok, key=lambda r: -(r["new"]["net_geo"] or -1e9))
    summary["top10_old"] = [r["name"] for r in by_old[:10]]
    summary["top10_new"] = [r["name"] for r in by_new[:10]]
    summary["top10_overlap"] = len(set(summary["top10_old"]) & set(summary["top10_new"]))
    print(f"  B: {len(ok)}/{len(out)} supervivientes re-corridos | dd medio {summary['dd_frontera_medio']}% -> MTM {summary['dd_mtm_medio']}%")
    return {"summary": summary, "rows": out}


def part_c(data):
    """C. dual_momentum con el runner nuevo (lab.portfolio) vs tabla publicada."""
    import dual_momentum as dm
    pub = {  # EVALUACION_PENDIENTES.md (motor viejo, curva diaria)
        "lb63": dict(cagr=4.68, dd=45.6, calmar=0.10),
        "lb126": dict(cagr=8.84, dd=50.4, calmar=0.18, swaps=108),
        "lb189": dict(cagr=7.94, dd=31.1, calmar=0.26),
        "top2_abs": dict(cagr=8.93, dd=45.4, calmar=0.20),
        "bh_eqpeso": dict(cagr=8.96, dd=54.0, calmar=0.17),
        "wf_calmar": {"W1": 0.72, "W2": 0.71, "W3": 0.31},
    }
    out = {"pub": pub}
    meseta = {}
    for lb in (63, 126, 189):
        r = dm.run_dual_mom(data, lookback=lb)
        meseta[f"lb{lb}"] = dict(cagr=round(r["cagr"], 2), dd=round(r["dd"], 1),
                                 calmar=round(r["calmar"] or 0, 3), swaps=r["swaps"])
    out["meseta_new"] = meseta
    grid = {}
    for tn in (1, 2):
        for af in (True, False):
            r = dm.run_dual_mom(data, lookback=126, top_n=tn, abs_filter=af)
            grid[f"top{tn}_abs{'si' if af else 'no'}"] = dict(cagr=round(r["cagr"], 2), dd=round(r["dd"], 1), calmar=round(r["calmar"] or 0, 3))
    out["grid_new"] = grid
    skip = {}
    for sk in (0, 21):
        r = dm.run_dual_mom(data, lookback=126, skip=sk)
        skip[f"skip{sk}"] = dict(cagr=round(r["cagr"], 2), dd=round(r["dd"], 1), calmar=round(r["calmar"] or 0, 3))
    out["skip_new"] = skip
    wf = {}
    for tag, y0, y1 in (("W1", 2011, 2015), ("W2", 2016, 2020), ("W3", 2021, 2026)):
        sl = {k: [r for r in v if y0 <= int(r["date"][:4]) <= y1] for k, v in data.items()}
        r = dm.run_dual_mom(sl)
        bb = dm.bh_geo(sl)
        wf[tag] = dict(cagr=round(r["cagr"], 2), dd=round(r["dd"], 1), calmar=round(r["calmar"] or 0, 3),
                       bh_cagr=round(bb["cagr"], 2), bh_dd=round(bb["dd"], 1))
    out["wf_new"] = wf
    costs = {}
    for comm in (0.0005, 0.0015, 0.0030):
        r = dm.run_dual_mom(data, lookback=126, commission=comm)
        costs[f"{comm*10000:.0f}bps"] = dict(cagr=round(r["cagr"], 2), dd=round(r["dd"], 1), calmar=round(r["calmar"] or 0, 3))
    out["costs_new"] = costs
    b = dm.bh_geo(data)
    out["bh_eqpeso_new"] = dict(cagr=round(b["cagr"], 2), dd=round(b["dd"], 1), calmar=round(b["calmar"] or 0, 3))
    print(f"  C: dual_momentum lb126 nuevo CAGR={meseta['lb126']['cagr']}% dd={meseta['lb126']['dd']}% (pub 8.84/50.4)")
    return out


def part_d(data):
    """D. vol_target (runner sin cambios) — chequeo de estabilidad vs publicado."""
    import vol_target as vt
    pub = {  # EVALUACION_PENDIENTES.md full-sample cap x2, GEO entre símbolos
        "0.08": dict(cagr=4.21, dd=28.3), "0.10": dict(cagr=5.18, dd=34.2),
        "0.12": dict(cagr=6.11, dd=39.7), "0.15": dict(cagr=7.43, dd=47.2),
    }
    out = {"pub": pub}
    meseta = {}
    for tv in (0.08, 0.10, 0.12, 0.15):
        row = [vt.run_vol_target(data, s, target_vol=tv) for s in vt.SYMS]
        prod = 1.0
        for m in row:
            prod *= (1 + m["cagr"] / 100)
        geo = (prod ** (1 / len(row)) - 1) * 100
        meseta[f"{tv:.2f}"] = dict(cagr=round(geo, 2), dd=round(max(m["dd"] for m in row), 1),
                                   per_sym={m["sym"]: dict(cagr=round(m["cagr"], 2), dd=round(m["dd"], 1)) for m in row})
    out["meseta_new"] = meseta
    sma200 = {}
    for s in vt.SYMS:
        m = vt.run_vol_target(data, s, target_vol=0.12, sma_filter=200)
        b = vt.bh_metrics(data, s)
        sma200[s] = dict(cagr=round(m["cagr"], 2), dd=round(m["dd"], 1), calmar=round(m["calmar"] or 0, 3),
                         bh_cagr=round(b["cagr"], 2), bh_dd=round(b["dd"], 1))
    out["sma200_new"] = sma200
    print(f"  D: vol_target 12% GEO nuevo CAGR={meseta['0.12']['cagr']}% dd={meseta['0.12']['dd']}% (pub 6.11/39.7)")
    return out


def part_e():
    """E. Pilotos ronda 2 — réplica corregida vs publicación congelada."""
    out = {}
    res_dir = BASE / "research" / "results"
    pil_dir = BASE / "research" / "pilots"
    for p in sorted(pil_dir.glob("*.json")):
        name = p.stem
        rj = res_dir / name / "results.json"
        if not rj.exists():
            out[name] = dict(error="sin results.json")
            continue
        r = json.loads(rj.read_text())
        plan = json.loads(p.read_text())
        rep = r.get("replication", {})
        wins = []
        for w in r.get("windows", []):
            wins.append(dict(start=w["window"]["start"], decision=w["decision"], ci=w["ci"],
                             prediction_met=w["prediction_met"],
                             cagr_candidate=w["scores"]["candidate"]["cagr"],
                             dd_candidate=w["scores"]["candidate"]["dd"]))
        out[name] = dict(
            replica=dict(cagr=rep.get("cagr"), dd=rep.get("dd")),
            publicado=plan.get("reference"),
            delta_cagr=r.get("delta_cagr"), delta_dd=r.get("delta_dd"),
            ventanas=wins,
            decisiones=[w["decision"] for w in wins],
        )
        print(f"  E: {name}: réplica CAGR={rep.get('cagr') and round(rep['cagr']*100,2)}% dd={rep.get('dd') and round(rep['dd']*100,2)}% | decisiones={out[name]['decisiones']}")
    return out


def part_f(data):
    """F. Extras del loteA con spec explícita + mapping de la lista 'robusta'."""
    bundle = json.loads((BASE / "cache/audit_bundles_v2/loteA_fixes.json").read_text())
    out = {}
    for name, v in bundle.items():
        spec = v.get("spec") if isinstance(v, dict) else None
        if not spec:
            continue
        per = engine.run_strategy(spec, data)
        a = agg(per)
        pub_agg = (v.get("agg") or {})
        out[name] = dict(new=a, pub=dict(n=pub_agg.get("n"), net_geo=pub_agg.get("ret_net"), dd=pub_agg.get("dd")),
                         spec_universe=spec.get("universe"))
        print(f"  F: {name[:40]:40s} nuevo net={a['net_geo']} dd={a['dd']} | pub net={pub_agg.get('ret_net')} dd={pub_agg.get('dd')}")
    out["_no_reconstruibles"] = [
        "3down_nofilter (+140%) — mapping ambiguo entre dip_3down_nofilter (EOD_C.md +215%) y familias del sweep; requiere ficha",
        "2down_above200 (+128%) — sin spec única reconstruible en caches; requiere ficha",
    ]
    return out


# ------------------------------------------------------------------ main ------
def main():
    snap, manifest = canonical_snapshot()
    print(f"Snapshot canónico: {snap.name[:16]}… (through {manifest['through']}, {len(manifest['symbols'])} símbolos)")
    data = load_data(snap)
    years = years_of(data)
    print(f"Historia común ALL4: {years:.2f} años\n")

    wfp = load_wfpostfix()
    results = {
        "fecha": "2026-12-05",
        "snapshot": dict(hash=snap.name, through=manifest["through"], borrow_spread_bps=manifest.get("borrow_spread_bps")),
        "years_all4": round(years, 2),
        "motor": dict(commission=engine.COMMISSION, mtm_dd=True, causal_entry=True),
    }
    print("A. Top-10 walk-forward postfix (motor corregido):")
    results["A_top10_wf"] = part_a(wfp, data)
    print("\nB. 126 supervivientes DSR (join por firma + dd MTM):")
    results["B_supervivientes"] = part_b(data, years)
    print("\nC. dual_momentum (runner nuevo sobre lab.portfolio):")
    results["C_dual_momentum"] = part_c(data)
    print("\nD. vol_target (runner dedicado, sin cambios):")
    results["D_vol_target"] = part_d(data)
    print("\nE. Pilotos ronda 2 (artefactos congelados):")
    results["E_pilotos"] = part_e()
    print("\nF. Extras loteA con spec explícita:")
    results["F_loteA_extras"] = part_f(data)

    OUT_JSON.write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str))
    print(f"\nEscrito {OUT_JSON.relative_to(BASE)}")
    return results


if __name__ == "__main__":
    main()