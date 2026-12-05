#!/usr/bin/env python3
"""Runner paralelo del mining masivo (2026-12-04).

DISENO ANTI-FALLO: NO reimplementa el loop de backtest. Cada worker llama exactamente a
engine.run_strategy(spec, data) — la fuente unica de verdad validada por las 5 auditorias.
Asi es imposible que el mining diverja del leaderboard (lección del gap-through: los loops
copiados a mano se desincronizan).

Paralelizacion: multiprocessing.Pool con chunking por spec. El data (CSV cargado) se pasa
una sola vez por worker via initializer (no se serializa por tarea).

Salida: cache/mine_results.json — lista de {name, fam, side, per_sym:{sym:{n,wr,ret_net,...}}, agg}
donde agg es la media geometrica entre simbolos (convencion del leaderboard).

Uso: python3 mine_run.py [--specs cache/mine_specs.json] [--out cache/mine_results.json] [--workers N]
"""
import json, os, sys, time
import multiprocessing as mp

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

_D = None  # se llena en cada worker via initializer


def _init():
    """Cada worker carga su propia copia del data desde disco (evita serializar por tarea).
    El forkserver/spawn de py3.14 no propaga globals del padre, asi que cargamos aqui."""
    global _D
    import engine
    _D = engine.load_universe()


def _run_one(spec):
    """Worker: corre UNA spec con el engine oficial. Devuelve metricas agregadas."""
    import engine
    try:
        per_sym = engine.run_strategy(spec, _D)
    except Exception as e:
        return {"name": spec["name"], "fam": spec.get("fam"), "side": spec.get("side"),
                "error": str(e)[:120], "agg": None}

    # agregado geo entre simbolos (convencion leaderboard/run_all)
    syms = [s for s in per_sym if per_sym[s]["n"] > 0]
    if not syms:
        return {"name": spec["name"], "fam": spec.get("fam"), "side": spec.get("side"),
                "per_sym": per_sym, "agg": None}

    prod_g = prod_n = 1.0
    n_tot = 0
    wr_num = 0.0
    dd_max = 0.0
    for s in syms:
        m = per_sym[s]
        prod_g *= (1 + m["ret_gross"] / 100)
        prod_n *= (1 + m["ret_net"] / 100)
        n_tot += m["n"]
        if m.get("wr") is not None:
            wr_num += m["wr"] * m["n"]
        dd_max = max(dd_max, m["dd"])
    k = len(syms)
    agg = {
        "n": n_tot,
        "wr": round(wr_num / max(n_tot, 1), 1),
        "ret_gross": round((prod_g ** (1 / k) - 1) * 100, 2),
        "ret_net": round((prod_n ** (1 / k) - 1) * 100, 2),
        "dd": round(dd_max, 1),
    }
    import hashlib
    firma = hashlib.md5(json.dumps({k: spec[k] for k in ("universe", "filter", "setup", "exit", "sl", "side")},
                                   sort_keys=True).encode()).hexdigest()[:12]
    return {"name": spec["name"], "fam": spec.get("fam"), "side": spec.get("side"),
            "setup_tag": spec.get("setup_tag"), "exit_fam": spec.get("exit_fam"),
            "firma": firma, "per_sym": per_sym, "agg": agg}


def main():
    import engine
    specs_path = os.path.join(BASE, "cache", "mine_specs.json")
    out_path = os.path.join(BASE, "cache", "mine_results.json")
    workers = os.cpu_count() or 4
    if "--specs" in sys.argv:
        specs_path = sys.argv[sys.argv.index("--specs") + 1]
    if "--out" in sys.argv:
        out_path = sys.argv[sys.argv.index("--out") + 1]
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])

    specs = json.load(open(specs_path))
    print(f"specs a correr: {len(specs)} | workers: {workers}")

    data = engine.load_universe()
    t0 = time.time()

    results = []
    done = 0
    # chunksize adaptativo para repartir carga parejo
    chunk = max(1, len(specs) // (workers * 64))
    # initializer sin args: cada worker carga su propia copia del data desde disco
    ctx = mp.get_context("fork")
    with ctx.Pool(workers, initializer=_init) as pool:
        for r in pool.imap_unordered(_run_one, specs, chunksize=chunk):
            results.append(r)
            done += 1
            if done % 5000 == 0:
                el = time.time() - t0
                rate = done / el
                eta = (len(specs) - done) / rate if rate > 0 else 0
                print(f"  {done}/{len(specs)} ({100*done/len(specs):.0f}%) | {rate:.0f}/s | ETA {eta/60:.1f} min")

    dt = time.time() - t0
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(results, f)

    ok = sum(1 for r in results if r.get("agg"))
    err = sum(1 for r in results if r.get("error"))
    cero = sum(1 for r in results if r.get("agg") and r["agg"]["n"] == 0)
    print(f"\nlisto en {dt/60:.1f} min | OK con trades: {ok} | 0 trades: {cero} | error: {err}")
    print(f"-> {out_path}")


if __name__ == "__main__":
    main()