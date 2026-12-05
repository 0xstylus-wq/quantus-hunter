"""Auditable research runner. All scored returns, including benchmarks, come from daily books."""
import argparse
import csv
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import sqlite3
import statistics
import subprocess
import tempfile

import engine
from lab.market import ROOT, verify, digest
from lab.registry import PILOTS
from lab.portfolio import metrics, simulate
from lab.diagnose import diagnose, excess_interval


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def key(value):
    return digest(canonical(value).encode())


def save(path, value, compressed=False):
    raw = canonical(value).encode()
    if compressed:
        raw = gzip.compress(raw,mtime=0)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(raw)
    os.replace(f.name,path)


def connect(path):
    con = sqlite3.connect(path,timeout=60)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS variants(family TEXT, round INTEGER, id TEXT, proposal TEXT,
                                            PRIMARY KEY(family,round,id));
        CREATE TABLE IF NOT EXISTS selections(cohort TEXT, round INTEGER, window TEXT, selection TEXT,
                                              PRIMARY KEY(cohort,round,window));
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, utc TEXT, run TEXT, stage TEXT, detail TEXT);
    """)
    return con


def event(db, run, stage, detail):
    with db:
        db.execute('INSERT INTO events(utc,run,stage,detail) VALUES(?,?,?,?)',
                   (datetime.now(timezone.utc).isoformat(),run,stage,canonical(detail)))


def reserve(db, family, rnd, proposals):
    with db:
        db.execute('BEGIN IMMEDIATE')
        for p in proposals:
            ident=key(p['rule'])
            previous=db.execute('SELECT proposal FROM variants WHERE family=? AND round=? AND id=?',
                                (family,rnd,ident)).fetchone()
            if previous and previous[0]!=canonical(p):
                raise ValueError('Predicción ya congelada para esta variante')
            db.execute('INSERT OR IGNORE INTO variants VALUES(?,?,?,?)',(family,rnd,ident,canonical(p)))
        n=db.execute('SELECT count(*) FROM variants WHERE family=? AND round=?',(family,rnd)).fetchone()[0]
        if n>3:
            raise ValueError('Máximo de tres variantes por familia y ronda')


def freeze(db, cohort, rnd, window, selection):
    with db:
        db.execute('INSERT OR IGNORE INTO selections VALUES(?,?,?,?)',(cohort,rnd,window,canonical(selection)))
        old=db.execute('SELECT selection FROM selections WHERE cohort=? AND round=? AND window=?',
                       (cohort,rnd,window)).fetchone()[0]
        if old!=canonical(selection):
            raise ValueError('Selección previa diferente para esta ventana')


def validate(plan):
    family, syms, base=PILOTS[plan['strategy']]
    if type(plan['round'])!=int or plan['round']<1:
        raise ValueError('Ronda entera positiva requerida')
    if not 1<=len(plan['variants'])<=3:
        raise ValueError('Registrar entre una y tres variantes')
    start=plan['train_start']
    seen=set()
    for w in plan['windows']:
        if not start<=w['train_end']<w['start']<=w['end'] or (seen and w['start']<=max(seen)):
            raise ValueError('Ventanas solapadas o entrenamiento posterior al test')
        seen.add(w['end'])
    if not seen:
        raise ValueError('Faltan ventanas')
    for p in plan['variants']:
        rule=p['rule']
        if set(rule)!=set(base) or rule==base or rule['kind']!=base['kind']:
            raise ValueError('La variante debe modificar parámetros de la regla registrada')
        # La familia willr lleva bb_kind (string) y trend (bool) además de enteros; el resto
        # de familias exige sólo parámetros enteros positivos.
        allowed_nonint = {'bb_kind','trend'} if rule['kind']=='willr' else set()
        for k,v in rule.items():
            if k=='kind': continue
            if k in allowed_nonint: continue
            if type(v)!=int or v<1:
                raise ValueError('Parámetros enteros positivos requeridos')
        if rule['kind']=='cross' and rule['fast']>=rule['slow']:
            raise ValueError('El cruce requiere fast < slow')
        if rule.get('top',1)>len(syms):
            raise ValueError('top excede el universo')
        if not p['hypothesis'].strip() or p['prediction'] not in ('lower_turnover','lower_drawdown'):
            raise ValueError('Falta hipótesis o predicción medible')
    if plan['reference']['end']<plan['reference']['start']:
        raise ValueError('Horizonte de referencia inválido')
    for field in ('url','published','captured','excerpt'):
        if not plan['source'].get(field):
            raise ValueError(f'Fuente incompleta: {field}')
    return family,syms,base


def load_bars(snapshot, strategy, syms):
    data = {s:engine.load_csv(snapshot/f'{s}.csv') for s in syms}
    if strategy == 'dual_momentum_126':
        # The published original anchors the 21-session schedule to IWM inception.
        first_common = max(rows[0]['date'] for rows in data.values())
        data = {s:[r for r in rows if r['date']>=first_common] for s,rows in data.items()}
    return data


def willr_book(data, rule, start=None, end=None, rates=None, fee=.0005):
    """Libro diario causal para Williams %R auténtico (señal al cierre, ejecución open siguiente).

    Esta envoltura existe porque la regla de reversión está implementada en bb_extra2 y no en
    lab.portfolio.simulate. Mantiene el mismo modelo autofinanciado que los demás pilotos:
    señal con cierre i, orden pendiente para la apertura i+1, fees sobre noción operada y
    mark-to-market diario. La historia previa a `start` se acumula como warm-up de indicadores;
    el libro arranca plano en 1.0 en la primera rueda evaluada (igual que lab.portfolio.simulate),
    por lo que una señal previa a la ventana no genera órdenes dentro de ella.
    """
    from bb_extra2 import make_fns as make_bb_fns

    if rule.get('kind') != 'willr' or set(data) != {'QQQ'}:
        raise ValueError('La variante Williams está registrada sólo para QQQ')
    rows = data['QQQ']
    buy, exit_fn = make_bb_fns(rule)(rows)
    book=[]; cash=1.0; shares=0.; pending=None; decision_date=None
    prev_equity=None; prev_close=None
    for i,row in enumerate(rows):
        d=row['date']
        if end and d>end: break
        trading = not start or d>=start
        # Ejecutar la orden decidida en el cierre anterior a la apertura de esta rueda.
        orders=[]; costs=0.
        if pending is not None and trading:
            target=pending
            # Resolver sobre patrimonio post-comisión, igual que lab.portfolio.simulate.
            equity=cash+shares*row['o']
            for _ in range(10):
                notionals={ 'QQQ':target*equity-shares*row['o'] } if target else {'QQQ':-shares*row['o']}
                equity=cash+shares*row['o']-fee*sum(abs(v) for v in notionals.values())
            amount=notionals['QQQ']
            if abs(amount)>=1e-12:
                px=row['o']; qty=amount/px; cost=abs(amount)*fee
                orders.append(dict(signal=decision_date,symbol='QQQ',quantity=qty,price=px,fee=cost))
                shares += qty; cash -= amount+cost; costs += cost
        pending=None
        # Atribución overnight/intraday igual que lab.portfolio.simulate (sin tasas ni financing).
        gap = {'QQQ':shares*(row['o']-prev_close)} if prev_close is not None else {}
        intra = {'QQQ':shares*(row['c']-row['o'])}
        equity=cash+shares*row['c']
        if trading:
            ret=(equity/prev_equity-1) if prev_equity else 0.
            book.append(dict(date=d,cash=cash,positions={'QQQ':shares} if abs(shares)>1e-12 else {},
                             fills=orders,equity=equity,ret=ret,exposure=(equity-cash)/equity,
                             overnight=gap,intraday=intra,interest=0.,
                             drawdown=None,costs=costs,financing=0.))
        # Señal con el cierre de la rueda; se ejecuta en la apertura siguiente. La máquina de
        # estados replica run_bb_kind: comprar sólo estando planos y vender sólo estando invertidos.
        # Sólo se registran señales dentro de la ventana evaluada (warm-up = indicadores, no posiciones).
        if trading and i>=30:
            if shares<=1e-12 and buy(i): pending=1.0; decision_date=d
            elif shares>1e-12 and exit_fn(i,[r['c'] for r in rows[:i+1]]): pending=0.0; decision_date=d
        prev_equity=equity; prev_close=row['c']
    # Recalcular drawdown sobre la curva del libro.
    peak=1.0
    for row in book:
        peak=max(peak,row['equity']); row['drawdown']=1-row['equity']/peak
    return book


def execute(plan,snapshot,archive,out):
    manifest=verify(snapshot)
    method_files = sorted((ROOT/'lab').glob('*.py'))+[ROOT/'engine.py']
    method=key({f.name:digest(f.read_bytes()) for f in method_files})
    identity=dict(method=method,snapshot=snapshot.name,plan=plan)
    run=key(identity)
    db=connect(archive)
    event(db,run,'requested',identity)
    folder=out/run
    folder.mkdir(parents=True,exist_ok=True)
    try:
        family,syms,base=validate(plan)
        if max(w['end'] for w in plan['windows'])>min(manifest['symbols'][s]['end'] for s in syms):
            raise ValueError('Snapshot insuficiente para la ventana solicitada')
        if plan['reference']['end']>manifest['through']:
            raise ValueError('Faltan datos para replicar la publicación')
        reserve(db,family,plan['round'],plan['variants'])
        save(folder/'spec.json',identity)
        revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
        save(folder/'revision.json',dict(checkout=revision,method=method,snapshot=snapshot.name))
        data=load_bars(snapshot,plan['strategy'],syms)
        with (snapshot/'DFF.csv').open() as src:
            rates={r['observation_date']:float(r['DFF'])/100 for r in csv.DictReader(src) if r['DFF'] not in ('.','')}
        def book(rule,start,end):
            if rule.get('kind')=='willr':
                return willr_book(data,rule,start,end,rates,fee=.0005)
            return simulate(data,rule,start,end,rates,fee=.0005,spread=manifest['borrow_spread_bps']/10000)
        # Reproduce the original over the historical publication horizon before testing variants.
        replication=book(base,plan['reference']['start'],plan['reference']['end'])
        measured=metrics(replication)
        save(folder/'original.json.gz',replication,True)
        results=dict(replication=measured, published=plan['reference'], delta_cagr=measured['cagr']-plan['reference']['cagr'],
                     delta_dd=measured['dd']-plan['reference']['dd'],windows=[])
        if plan['strategy']=='dual_momentum_126_ampliado':
            results.update(delta_cagr=None,delta_dd=None)
        for w in plan['windows']:
            fits=[]
            for p in plan['variants']:
                training=book(p['rule'],plan['train_start'],w['train_end'])
                fit=dict(id=key(p['rule']),rule=p['rule'],hypothesis=p['hypothesis'],prediction=p['prediction'],
                         metrics=metrics(training),vol=statistics.stdev(r['ret'] for r in training)*252**.5)
                fits.append(fit)
                event(db,run,'training',dict(end=w['train_end'],fit=fit))
            selected=sorted(fits,key=lambda f:(-f['metrics']['cagr'],f['id']))[0]
            selection=dict(identity=run,training=fits,selected=selected['id'])
            freeze(db,plan['strategy'],plan['round'],w['start'],selection)
            save(folder/(w['start']+'-selection.json'),selection)
            rules=dict(candidate=selected['rule'],original=base,passive={'kind':'passive'},
                       risk={'kind':'risk','target_vol':selected['vol']})
            books={name:book(rule,w['start'],w['end']) for name,rule in rules.items()}
            scores={name:metrics(b) for name,b in books.items()}
            ci=excess_interval(books['candidate'],books['passive'])
            c=scores['candidate']
            improved=c['cagr']>max(scores['original']['cagr'],scores['passive']['cagr'])
            within_risk=c['dd']<=scores['risk']['dd']
            decision='inconclusa' if ci[0]<=0<=ci[1] else 'descartada'
            if improved and within_risk and ci[0]>0:
                decision='candidata a paper'
            diag=diagnose(books['candidate'])
            original=diagnose(books['original'])
            prediction=(diag['turnover']<original['turnover'] if selected['prediction']=='lower_turnover'
                        else c['dd']<scores['original']['dd'])
            for name,b in books.items():
                save(folder/f"{w['start']}-{name}.json.gz",b,True)
            result=dict(window=w, scores=scores, ci=ci, decision=decision, prediction_met=prediction,
                        selected=selected['rule'],training_vol=selected['vol'],attribution=diag)
            results['windows'].append(result)
            event(db,run,'scored',dict(window=w,decision=decision,prediction_met=prediction))
        save(folder/'results.json',results)
        report(folder,plan,results)
        event(db,run,'complete',dict(result=key(results)))
        return folder
    except Exception as exc:
        event(db,run,'error',str(exc))
        raise
    finally:
        db.close()


def report(folder,plan,r):
    p=r['replication']
    willr = plan['strategy']=='willr5_90_exit_sma5'
    cash_note = ('El libro NO remunera efectivo a DFF (convención del torneo u10 para mantener '
                 'comparabilidad con el motor corregido); la caja rende cero.' if willr else
                 'El libro remunera efectivo a DFF previo y cobra DFF + 100 pb sobre deuda. '
                 'Las cifras publicadas pueden usar otra ejecución, otra curva de riesgo o efectivo sin remunerar.')
    lines=[f"# Investigación de {plan['strategy']}",'',f"Snapshot y reglas en spec.json. Ronda {plan['round']}.",
           '',f"Réplica original: CAGR {p['cagr']:.2%}, caída {p['dd']:.2%}. Diferencias frente a publicación: " +
           (f"{100*r['delta_cagr']:+.2f} y {100*r['delta_dd']:+.2f} puntos, respectivamente." if r['delta_cagr'] is not None else "universos diferentes."),
           '', cash_note,
           '', '| Ventana | Cartera | CAGR neto | Caída máxima | Fills |','|---|---|---:|---:|---:|']
    if plan['strategy']=='dual_momentum_126_ampliado':
        lines[4] = (f"Extensión a diez ETFs: CAGR {p['cagr']:.2%}, caída {p['dd']:.2%}. "
                    "La referencia publicada corresponde a cuatro ETFs. La comparación directa se entrega en el piloto dual_momentum_126.")
    for w in r['windows']:
        for name,m in w['scores'].items():
            lines.append(f"| {w['window']['start']} | {name} | {m['cagr']:.2%} | {m['dd']:.2%} | {m['fills']} |")
    for w in r['windows']:
        a=w['attribution']
        lines.extend(['',f"## {w['window']['start']} a {w['window']['end']}",'',
                      f"**{w['decision']}**. IC pareado del exceso de CAGR [{w['ci'][0]:.2%}, {w['ci'][1]:.2%}]. "
                      f"Predicción cumplida: {w['prediction_met']}. Objetivo de volatilidad estimado en entrenamiento: {w['training_vol']:.2%}.",
                      '',f"Por unidad inicial: nocturno {a['overnight']:+.4f}, intradiario {a['intraday']:+.4f}, "
                      f"interés {a['interest']:+.4f}, financiación {w['scores']['candidate']['financing']:.4f}, "
                      f"comisiones {w['scores']['candidate']['costs']:.4f}. Exposición media {a['avg_exposure']:.1%}. "
                      f"Mayor tiempo bajo máximo: {a['underwater_sessions']} ruedas. Cinco mejores episodios: {a['top5_pnl']:+.4f}.",
                      '', 'Operaciones, contribución por ETF y por año en results.json.'])
    lines+=['','Estas ventanas son retrospectivas. La observación prospectiva comienza después de congelar el método aprobado.']
    (folder/'informe.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('--state',type=Path,default=ROOT/'research-state')
    a=parser.parse_args()
    a.state.mkdir(parents=True,exist_ok=True)
    print(execute(json.loads(a.plan.read_text()),a.snapshot,a.state/'history.sqlite',a.state/'runs'))
