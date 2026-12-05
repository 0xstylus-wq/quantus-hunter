"""Actualizar históricos a partir de un snapshot validado."""
import os, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data')
SYMBOLS = ("SPY", "QQQ", "DIA", "IWM")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
      "Accept": "text/html,application/json",
      "Accept-Language": "en-US,en;q=0.9"}


_OPENER = None

def _get_opener():
    """Opener con warm-up en finance.yahoo.com: evita el 429 de IPs datacenter
    (fix operativo 2026-12-04: query1 directo devuelve 429, con session precalentada funciona)."""
    global _OPENER
    if _OPENER is not None: return _OPENER
    op = urllib.request.build_opener()
    op.addheaders = list(UA.items())
    try:
        op.open("https://finance.yahoo.com/quote/SPY/", timeout=10)
    except Exception:
        pass   # el warm-up puede fallar; el chart a veces igual pasa
    time.sleep(2)   # el sleep es parte de lo que hace funcionar el truco (verificado 2026-12-04)
    _OPENER = op
    return op


def main():
    """Refresh confirmed sessions, including historical corrections and distributions."""
    import argparse
    import datetime as dt
    from zoneinfo import ZoneInfo
    from lab.market import snapshot, UNIVERSE
    from shutil import copyfile
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true", help="Reconciliar historia completa (también por defecto)")
    parser.add_argument("--through", default=str(dt.datetime.now(ZoneInfo("America/New_York")).date() - dt.timedelta(days=1)))
    args = parser.parse_args()
    path = snapshot(Path(DATA)/"snapshots", args.through)
    # Publish only when all instruments and rates were fetched and checked together.
    import tempfile
    for sym in UNIVERSE:
        with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as tmp:
            name = tmp.name
        copyfile(path/f"{sym}.csv", name)
        os.replace(name, Path(DATA)/f"{sym}.csv")
    print(path)

if __name__ == "__main__":
    main()
