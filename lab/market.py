"""Inmutable daily source snapshots. Adjust the whole history on every refresh."""
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
from pathlib import Path
import tempfile
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from update_data import _get_opener, UA

ROOT = Path(__file__).resolve().parents[1]
UNIVERSE = ('SPY','QQQ','DIA','IWM','EFA','EEM','IEF','TLT','GLD','VNQ')
RATE_URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF&cosd=1999-12-15'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def chart(symbol):
    import time
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
           f'?period1=946684800&period2={int(time.time())}&interval=1d&events=div%2Csplit')
    with _get_opener().open(urllib.request.Request(url,headers=UA),timeout=45) as response:
        return url, json.load(response)['chart']['result'][0]


def normalize(symbol, payload, through):
    if payload['meta']['symbol'] != symbol or payload['meta']['dataGranularity'] != '1d':
        raise ValueError(f'{symbol}: instrumento o frecuencia incorrectos')
    zone = ZoneInfo(payload['meta']['exchangeTimezoneName'])
    def day(t):
        return dt.datetime.fromtimestamp(t, zone).date().isoformat()
    quotes = payload['indicators']['quote'][0]
    adjusted = payload['indicators']['adjclose'][0]['adjclose']
    rows = []
    for i,t in enumerate(payload['timestamp']):
        date = day(t)
        if date > through:
            continue
        row = [date] + [quotes[k][i] for k in ('open','high','low','close')] + [adjusted[i]]
        if any(v is None or not math.isfinite(v) or v <= 0 for v in row[1:]):
            raise ValueError(f'{symbol} {date}: precio ausente o inválido')
        _,o,h,l,c,_ = row
        if min(o,c) < l-.0001 or max(o,c) > h+.0001 or (rows and rows[-1][0]>=date):
            raise ValueError(f'{symbol} {date}: OHLC o calendario inconsistente')
        rows.append(row)
    if not rows:
        raise ValueError(f'{symbol}: sin barras completas')
    events = {}
    for kind, group in payload.get('events',{}).items():
        events[kind] = {day(e['date']): e for e in group.values() if day(e['date']) <= through}
    sessions = {r[0] for r in rows}
    if any(d not in sessions for group in events.values() for d in group):
        raise ValueError(f'{symbol}: evento sin barra de mercado')
    # Yahoo OHLC already incorporates splits. Check changes in the dividend factor.
    for previous,current in zip(rows, rows[1:]):
        day_events = sum(events.get(k,{}).get(current[0],{}).get('amount',0)
                         for k in ('dividends','capitalGains'))
        expected = 1 - day_events / previous[4]
        observed = (previous[5]/previous[4]) / (current[5]/current[4])
        if abs(expected-observed) > .001:
            raise ValueError(f'{symbol} {current[0]}: ajuste sin conciliar {observed} vs {expected}')
    return rows, events


def snapshot(dest, through, rates=None):
    # Only completed sessions; today is excluded even after market close.
    if dt.date.fromisoformat(through) >= dt.datetime.now(ZoneInfo('America/New_York')).date():
        raise ValueError('Usar como corte una fecha anterior a hoy en Nueva York')
    dest = Path(dest)
    dest.mkdir(parents=True,exist_ok=True)
    manifest = {'through':through,'symbols':{},'rate_series':'DFF','borrow_spread_bps':100}
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        stage = Path(temp)
        for sym in UNIVERSE:
            url, payload = chart(sym)
            rows, events = normalize(sym,payload,through)
            buf = io.StringIO()
            csv.writer(buf,lineterminator='\n').writerows(rows)
            (stage/f'{sym}.csv').write_text(buf.getvalue())
            (stage/f'{sym}.events.json').write_text(json.dumps(events,sort_keys=True))
            manifest['symbols'][sym] = {'source':url.split('&period2=')[0], 'start':rows[0][0],
                                        'end':rows[-1][0], 'bars':len(rows)}
        ends = {v['end'] for v in manifest['symbols'].values()}
        if len(ends)!=1 or (dt.date.fromisoformat(through)-dt.date.fromisoformat(min(ends))).days>4:
            raise ValueError(f'Cobertura incompleta al corte {through}: {ends}')
        if rates:
            raw = Path(rates).read_bytes()
        else:
            with urllib.request.urlopen(RATE_URL,timeout=45) as response:
                raw = response.read()
        series = list(csv.reader(io.StringIO(raw.decode())))
        if series[0]!=['observation_date','DFF']:
            raise ValueError('Formato inesperado de DFF')
        buf = io.StringIO()
        csv.writer(buf,lineterminator='\n').writerows([series[0]]+[r for r in series[1:] if r[0]<=through])
        (stage/'DFF.csv').write_text(buf.getvalue())
        manifest['rate_source'] = RATE_URL
        manifest['files'] = {p.name:digest(p.read_bytes()) for p in sorted(stage.iterdir())}
        encoded = json.dumps(manifest,sort_keys=True,indent=2).encode()
        target = dest/digest(encoded)
        (stage/'manifest.json').write_bytes(encoded)
        if not target.exists():
            # Copy via a sibling staging directory under the same filesystem.
            os.rename(stage,target)
        verify(target)
        return target


def verify(path):
    path = Path(path)
    encoded = (path/'manifest.json').read_bytes()
    manifest = json.loads(encoded)
    if digest(encoded)!=path.name or any(digest((path/f).read_bytes())!=h for f,h in manifest['files'].items()):
        raise ValueError('Snapshot modificado')
    return manifest


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument('dest')
    p.add_argument('through')
    p.add_argument('--rates')
    args = p.parse_args()
    print(snapshot(args.dest,args.through,args.rates))
