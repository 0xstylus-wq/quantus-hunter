#!/usr/bin/env python3
"""Runner paralelo del mining SHORT (espejo de mine_run.py pero usa mine_short.run_short_strategy).

Misma filosofia anti-fallo: no reimplementa nada nuevo, llama al runner short dedicado.
Los workers cargan su propia copia del data desde disco en el initializer.
"""
import json, os, sys, time
import multiprocessing as mp

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

_D = None


def _init():
    global _D
    import engine
    _D = engine.load_universe()


def _run_one(spec):
    """Worker: corre UNA spec short con el runner dedicado."""
    from mine_short import run_short_strategy, agg_geo
    try:
        per_sym = run_short_strategy(spec, _D)
    except Exception as e:
        return {"name": spec["name"], "fam": spec.get("fam"), "side": "short",
                "error": str(e)[:120], "agg": None}
    from mine_specs import signature
    agg = agg_geo(per_sym)
    return {"name": spec["name"], "fam": spec.get("fam"), "side": "short",
            "firma": signature(spec), "setup_tag": spec.get("setup_tag"), "exit_fam": spec.get("exit_fam"),
            "per_sym": per_sym, "agg": agg}


def main():
    specs_path = os.path.join(BASE, "cache", "mine_specs_short.json")
    out_path = os.path.join(BASE, "cache", "mine_results_short.json")
    workers = os.cpu_count() or 4
    if "--specs" in sys.argv: specs_path = sys.argv[sys.argv.index("--specs") + 1]
    if "--out" in sys.argv: out_path = sys.argv[sys.argv.index("--out") + 1]
    if "--workers" in sys.argv: workers = int(sys.argv[sys.argv.index("--workers") + 1])

    specs = json.load(open(specs_path))
    print(f"specs short a correr: {len(specs)} | workers: {workers}")
    t0 = time.time()
    results = []; done = 0
    chunk = max(1, len(specs) // (workers * 64))
    ctx = mp.get_context("fork")
    with ctx.Pool(workers, initializer=_init) as pool:
        for r in pool.imap_unordered(_run_one, specs, chunksize=chunk):
            results.append(r); done += 1
            if done % 5000 == 0:
                el = time.time() - t0; rate = done / el
                eta = (len(specs) - done) / rate if rate > 0 else 0
                print(f"  {done}/{len(specs)} ({100*done/len(specs):.0f}%) | {rate:.0f}/s | ETA {eta/60:.1f} min")
    dt = time.time() - t0
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(results, f)
    ok = sum(1 for r in results if r.get("agg"))
    err = sum(1 for r in results if r.get("error"))
    print(f"\nlisto en {dt/60:.1f} min | OK con trades: {ok} | error: {err}")
    print(f"-> {out_path}")


if __name__ == "__main__":
    main()