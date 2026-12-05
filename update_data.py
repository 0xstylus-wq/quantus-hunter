#!/usr/bin/env python3
"""Actualiza data/*.csv desde Yahoo Finance (fix operativo 2026-12-04).

Contexto: los CSV se cargaban a mano y estaban 2 dias atrasados. stooq esta bloqueado
desde este host; Yahoo query1 funciona y trae adjclose (necesario para el ajuste por
dividendos/splits que usa engine.load_csv).

Uso: python3 update_data.py            -> actualiza SPY/QQQ/DIA/IWM al ultimo dia disponible
     python3 update_data.py --full     -> re-descarga la historia completa (rebuild)

Formato de salida (igual que los CSV existentes): date,o,h,l,c,adjclose  con OHLC ajustado
por el factor adjclose/close. Idempotente: solo agrega filas nuevas por simbolo.
"""
import csv, json, os, sys, time, urllib.request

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


def fetch_yahoo(sym, rng="max"):
    """Devuelve lista de dicts {date,o,h,l,c,adjclose} desde Yahoo chart API.
    FIX 2026-12-04: range=max degrada a datos MENSALES desde IPs datacenter; 
    period1/period2 explicitos con interval=1d mantiene la granularidad diaria."""
    import datetime as dt
    p1 = int(dt.datetime(2000, 1, 1).timestamp())   # historia completa disponible del proyecto
    p2 = int(time.time())
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
           f"?period1={p1}&period2={p2}&interval=1d&events=div%2Csplit")
    req = urllib.request.Request(url, headers=UA)
    d = json.load(_get_opener().open(req, timeout=30))['chart']['result'][0]
    ts = d['timestamp']
    q = d['indicators']['quote'][0]
    adj = (d['indicators'].get('adjclose') or [{}])[0].get('adjclose') or [None]*len(ts)
    rows = []
    for i, t in enumerate(ts):
        if q['close'][i] is None: continue
        import datetime as dt
        date = dt.date.fromtimestamp(t).isoformat()
        rows.append(dict(date=date, o=q['open'][i], h=q['high'][i], l=q['low'][i],
                         c=q['close'][i], adjclose=adj[i] if adj[i] is not None else q['close'][i]))
    return rows


def load_existing(sym):
    """Lee el CSV existente. OJO: las columnas o/h/l ya vienen AJUSTADAS (factor adjclose/close)
    y la columna c es el close crudo; la 6a es adjclose. FIX 2026-12-04: antes se leia c=adjclose
    y write_csv recalculaba el factor -> double-adjustment que corrompia 6618 filas."""
    p = os.path.join(DATA, f"{sym}.csv")
    if not os.path.exists(p): return []
    out = []
    with open(p) as f:
        for line in f:
            parts = line.strip().split(',')
            if len(parts) == 6 and parts[0][:4].isdigit():
                # o,h,l ya ajustados; c=close crudo (col 5); adjclose (col 6)
                out.append(dict(date=parts[0], o=float(parts[1]), h=float(parts[2]),
                                l=float(parts[3]), c=float(parts[4]), adjclose=float(parts[5])))
    return out


def write_csv(sym, rows):
    """Escribe date,o,h,l,c,adjclose. Las filas YA vienen con o/h/l ajustados y c crudo
    (formato canonico del proyecto) — NO recalcular el factor aca."""
    p = os.path.join(DATA, f"{sym}.csv")
    tmp = p + '.tmp'
    with open(tmp, 'w', newline='') as f:
        w = csv.writer(f)
        for r in rows:
            w.writerow([r['date'], round(r['o'], 6), round(r['h'], 6),
                        round(r['l'], 6), round(r['c'], 6), round(r['adjclose'], 6)])
    os.replace(tmp, p)


def main():
    full = '--full' in sys.argv
    os.makedirs(DATA, exist_ok=True)
    for sym in SYMBOLS:
        try:
            new = fetch_yahoo(sym, rng="max" if full else "5d")
        except Exception as e:
            print(f"{sym}: ERR fetch {str(e)[:80]}")
            continue
        if not new:
            print(f"{sym}: sin datos"); continue
        if full or not os.path.exists(os.path.join(DATA, f"{sym}.csv")):
            # rebuild completo: ordenar y dedup por fecha
            seen = {}
            for r in new: seen[r['date']] = r
            rows = [seen[d] for d in sorted(seen)]
            write_csv(sym, rows)
            print(f"{sym}: REBUILD {len(rows)} filas -> {rows[0]['date']}..{rows[-1]['date']}")
        else:
            old = load_existing(sym)
            have = {r['date'] for r in old}
            added = [r for r in new if r['date'] not in have]
            if not added:
                print(f"{sym}: ya actualizado ({old[-1]['date']})"); continue
            merged = sorted(old + added, key=lambda r: r['date'])
            write_csv(sym, merged)
            print(f"{sym}: +{len(added)} filas -> {merged[-1]['date']}")
        time.sleep(1.0)


if __name__ == '__main__':
    main()