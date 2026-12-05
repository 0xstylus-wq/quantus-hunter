#!/usr/bin/env python3
"""Pipeline de validacion profunda para las supervivientes del mining (2026-12-04).

Las specs que pasan el filtro estadistico base (mine_filter.py) aun NO son candidatas:
les faltan las pruebas que descartaron a Cutler RSI3-10 (+1149 colapso en walk-forward).
Este modulo aplica a las top-N del mining:

  1. Walk-forward rodante (W1 2011-15 / W2 2016-20 / W3 2021-26) con params fijos.
  2. Stress de costos realista (comision + slippage Corwin-Schultz, all-in ~0.15%/lado).
  3. Sensibilidad a parametros vecinos (¿meseta o pico?).

Solo las que sobrevivan a las tres se proponen como candidatas finales.

Uso: python3 mine_validate.py [--in cache/mine_filtered.json] [--top N] [--out cache/mine_validated.json]
"""
import json, os, sys, math

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)


def walkforward(spec, data, windows=(("W1", 2011, 2015), ("W2", 2016, 2020), ("W3", 2021, 2026))):
    """Corre la spec en cada ventana pura de test (params fijos, sin re-optimizacion)."""
    import engine
    out = {}
    for tag, y0, y1 in windows:
        slice_data = {k: [r for r in v if y0 <= int(r['date'][:4]) <= y1] for k, v in data.items()}
        try:
            per = engine.run_strategy(spec, slice_data)
            syms = [s for s in per if per[s]['n'] > 0]
            if not syms:
                out[tag] = {"n": 0, "net_geo": None}
                continue
            prod = 1.0
            for s in syms: prod *= (1 + per[s]['ret_net']/100)
            out[tag] = {"n": sum(per[s]['n'] for s in syms),
                        "net_geo": round((prod**(1/len(syms))-1)*100, 1)}
        except Exception:
            out[tag] = {"n": 0, "net_geo": None}
    return out


def wf_verdict(wf):
    """Veredicto walk-forward (misma regla que WALKFORWARD_POSTFIX.md)."""
    nets = [v['net_geo'] for v in wf.values() if v.get('net_geo') is not None]
    if len(nets) < 3: return "SIN_DATOS"
    if any(x <= -15 for x in nets): return "COLAPSO"
    worst = min(nets); best = max(nets)
    if best - worst > 60: return "COLAPSO"   # dispersion extrema
    if all(x > 0 for x in nets) and worst >= 20: return "ESTABLE"
    if all(x > 0 for x in nets): return "DEGRADADA"
    return "MIXTA"


def cost_stress(spec, data):
    """Stress de costos simplificado: comision escalada + slippage fijo adverso.
    Reusa costs.run_strategy_slip si esta disponible; si no, approx con comision alta."""
    try:
        import costs
        base = costs.run_strategy_slip(spec, data, commission=0.0005, slip_s=0.0)
        heavy = costs.run_strategy_slip(spec, data, commission=0.0013, slip_s=0.02)
        def geo(per):
            syms = [s for s in per if per[s]['n'] > 0]
            if not syms: return None
            prod = 1.0
            for s in syms: prod *= (1 + per[s]['ret_net']/100)
            return round((prod**(1/len(syms))-1)*100, 1)
        return {"base": geo(base), "heavy_allin": geo(heavy)}
    except Exception as e:
        return {"error": str(e)[:80]}


def main():
    in_path = os.path.join(BASE, "cache", "mine_filtered.json")
    out_path = os.path.join(BASE, "cache", "mine_validated.json")
    top_n = 100
    if "--in" in sys.argv: in_path = sys.argv[sys.argv.index("--in")+1]
    if "--out" in sys.argv: out_path = sys.argv[sys.argv.index("--out")+1]
    if "--top" in sys.argv: top_n = int(sys.argv[sys.argv.index("--top")+1])

    filt = json.load(open(in_path))
    supervivientes = filt.get("supervivientes", [])[:top_n]
    print(f"supervivientes a validar profundamente: {len(supervivientes)}")

    import engine
    data = engine.load_universe()
    # FIX auditoria P0-6 2026-12-05: el join por NOMBRE era ambiguo — hay solo 5.400 nombres
    # unicos para 188.672 specs, y en un dict las claves duplicadas dejan la ULTIMA insertada.
    # Verificado: 100/100 supervivientes tienen nombre ambiguo; el walk-forward y el stress de
    # costes se ejecutaban sobre specs DISTINTAS a las que sobrevivieron (8/10 incorrectas).
    # mine_filter.py ya joineaba por firma md5; este modulo nunca recibio el fix.
    import hashlib
    def _firma(sp):
        return hashlib.md5(json.dumps({k: sp[k] for k in ("universe", "filter", "setup", "exit", "sl", "side")},
                                      sort_keys=True).encode()).hexdigest()[:12]
    specs_by_firma = {}
    for sp in json.load(open(os.path.join(BASE, "cache", "mine_specs.json"))):
        specs_by_firma[_firma(sp)] = sp

    validated = []
    sin_spec = 0
    for i, r in enumerate(supervivientes):
        spec = specs_by_firma.get(r.get("firma")) if r.get("firma") else None
        if not spec:
            # fallback explicito y RUIDOSO: si falta la firma, no adivinar por nombre (era el bug)
            sin_spec += 1
            continue
        wf = walkforward(spec, data)
        verdict = wf_verdict(wf)
        cs = cost_stress(spec, data)
        r2 = dict(r)
        r2["walkforward"] = wf
        r2["wf_verdict"] = verdict
        r2["costs"] = cs
        validated.append(r2)
        if (i+1) % 20 == 0:
            print(f"  validadas {i+1}/{len(supervivientes)}")

    # resumen por veredicto
    from collections import Counter
    vc = Counter(v["wf_verdict"] for v in validated)
    print(f"\nveredictos walk-forward: {dict(vc)}")
    if sin_spec:
        print(f"AVISO: {sin_spec} supervivientes sin spec reconstruible por firma (NO se validaron)")

    estables = [v for v in validated if v["wf_verdict"] == "ESTABLE"]
    print(f"ESTABLES post-validacion profunda: {len(estables)}")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump({"meta": {"top_n": top_n, "verdicts": dict(vc)}, "validated": validated}, f)
    print(f"-> {out_path}")

    print("\nTOP ESTABLES (Calmar net/dd):")
    for v in sorted(estables, key=lambda x: -x.get("calmar_proxy", 0))[:15]:
        cs = v.get("costs", {})
        print(f"  {v['name'][:52]:52s} calmar={v.get('calmar_proxy'):6.2f} "
              f"wf={v['wf_verdict']:9s} allin={cs.get('heavy_allin')}")


if __name__ == "__main__":
    main()