#!/usr/bin/env python3
"""Modo bucle continuo: descubrimiento + backtest en rondas encadenadas.
Se usa con `nohup python3 hunt.py &` o como automation. Cada ronda:
 1) discover.run_round() (crawl de fuentes, suma a cache/queue.json)
 2) run_all.main() (backtests incrementales -> cache/results.json + leaderboard)
Duerme entre rondas para no abusar de las fuentes."""
import time, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import discover
import run_all

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 24
SLEEP = int(sys.argv[2]) if len(sys.argv) > 2 else 300

for i in range(ROUNDS):
    print(f"\n########## HUNT ROUND {i+1}/{ROUNDS} @ {time.strftime('%F %T')} ##########")
    t0 = time.time()
    try:
        discover.run_round()
    except Exception as e:
        print("discover fatal:", str(e)[:200])
    try:
        run_all.main()
    except Exception as e:
        print("run_all fatal:", str(e)[:200])
    try:
        import enrich
        enrich.main(['enrich.py', '--limit', '4'])   # argv explicito: hunt no pasa --limit
    except SystemExit:
        pass
    except Exception as e:
        print("enrich fatal:", str(e)[:200])
    print(f"ronda completa en {time.time()-t0:.0f}s")
    if i < ROUNDS - 1:
        time.sleep(SLEEP)
