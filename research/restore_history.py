"""Initialize a new server's research archive from the versioned pilot history."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.research import connect


def restore(state):
    state.mkdir(parents=True,exist_ok=True)
    archive=state/'history.sqlite'
    tables=json.loads((ROOT/'research/history/journal.json').read_text())
    db=connect(archive)
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if any(db.execute(f'SELECT 1 FROM {name} LIMIT 1').fetchone()
                   for name in ('variants','selections','events')):
                raise ValueError('El archivo de destino ya contiene experimentos')
            for name,ncols in [('variants',4),('selections',4),('events',5)]:
                marks=','.join('?' for _ in range(ncols))
                db.executemany(f'INSERT INTO {name} VALUES ({marks})',tables[name])
    finally:
        db.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--state',type=Path,default=ROOT/'research-state')
    restore(p.parse_args().state)
