"""Freeze a selected rule prospectively, then mark it on newer complete sessions."""
import argparse
import csv
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from lab.market import verify
from lab.research import key, save, metrics, simulate, engine, ROOT, digest


def freeze(run, output):
    spec=json.loads((run/'spec.json').read_text())
    last=json.loads((run/'results.json').read_text())['windows'][-1]
    if last['decision']!='candidata a paper':
        raise ValueError('La última ventana no cumple los criterios de seguimiento')
    lock=dict(strategy=spec['plan']['strategy'],rule=last['selected'],method=spec['method'],
              source_run=run.name,freeze_utc=datetime.now(timezone.utc).isoformat())
    with output.open('x') as f:
        json.dump(lock,f,sort_keys=True)


def mark(lock, snapshot, out):
    from lab.registry import PILOTS
    manifest=verify(snapshot)
    method=key({f.name:digest(f.read_bytes()) for f in sorted((ROOT/'lab').glob('*.py'))+[ROOT/'engine.py']})
    if method!=lock['method']:
        raise ValueError('Ejecutar la versión congelada del método')
    start=str(datetime.fromisoformat(lock['freeze_utc']).date()+timedelta(days=1))
    syms=PILOTS[lock['strategy']][1]
    if min(manifest['symbols'][s]['end'] for s in syms)<start:
        raise ValueError('Aún no hay ruedas posteriores a la congelación')
    data={s:engine.load_csv(snapshot/f'{s}.csv') for s in syms}
    with (snapshot/'DFF.csv').open() as f:
        rates={r['observation_date']:float(r['DFF'])/100 for r in csv.DictReader(f) if r['DFF'] not in ('','.')}
    book=simulate(data,lock['rule'],start=start,rates=rates,spread=manifest['borrow_spread_bps']/10000)
    save(out,dict(lock=lock,snapshot=snapshot.name,metrics=metrics(book),book=book),True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    commands=p.add_subparsers(dest='cmd',required=True)
    f=commands.add_parser('freeze')
    f.add_argument('run',type=Path)
    f.add_argument('output',type=Path)
    m=commands.add_parser('mark')
    m.add_argument('lock',type=Path)
    m.add_argument('snapshot',type=Path)
    m.add_argument('output',type=Path)
    a=p.parse_args()
    if a.cmd=='freeze':
        freeze(a.run,a.output)
    else:
        mark(json.loads(a.lock.read_text()),a.snapshot,a.output)
