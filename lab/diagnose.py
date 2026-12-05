"""Attribution of daily P&L and paired moving-block uncertainty."""
from collections import defaultdict
import math
import random


def diagnose(book):
    by_symbol = defaultdict(float)
    by_year = defaultdict(float)
    episodes = []
    open_trades = {}
    longest = underwater = 0
    for i,row in enumerate(book):
        for sym in row['overnight']:
            fills = [f for f in row['fills'] if f['symbol']==sym]
            pnl = row['overnight'][sym]+row['intraday'][sym]-sum(f['fee'] for f in fills)
            by_symbol[sym] += pnl
            if fills and sym not in open_trades:
                open_trades[sym] = dict(symbol=sym,start=row['date'],start_i=i,pnl=0.,underwater=0,
                                        underwater_streak=0,entry=fills[0]['price'])
            if sym in open_trades:
                t=open_trades[sym]
                t['pnl'] += pnl
                t['underwater_streak'] = t['underwater_streak']+1 if t['pnl']<0 else 0
                t['underwater'] = max(t['underwater'],t['underwater_streak'])
                if sym not in row['positions'] or i==len(book)-1:
                    t.update(end=row['date'],days=i-t.pop('start_i')+1,
                             open=sym in row['positions'],exit=fills[-1]['price'] if fills and sym not in row['positions'] else None)
                    episodes.append(open_trades.pop(sym))
        underwater = underwater+1 if row['drawdown']>1e-12 else 0
        longest=max(longest,underwater)
        by_year[row['date'][:4]] += row['equity']-row['equity']/(1+row['ret'])
    ordered=sorted(episodes,key=lambda t:-t['pnl'])
    return dict(by_symbol=dict(by_symbol),by_year=dict(by_year),top5=ordered[:5],
                top5_pnl=sum(t['pnl'] for t in ordered[:5]),episodes=episodes,
                underwater_sessions=longest,avg_exposure=sum(r['exposure'] for r in book)/len(book),
                overnight=sum(sum(r['overnight'].values()) for r in book),
                intraday=sum(sum(r['intraday'].values()) for r in book),
                interest=sum(r['interest'] for r in book),turnover=sum(abs(f['quantity']*f['price'])/r['equity'] for r in book for f in r['fills']))


def excess_interval(book, passive, draws=1000, block=21):
    if [r['date'] for r in book]!=[r['date'] for r in passive]:
        raise ValueError('El bootstrap requiere las mismas sesiones')
    n=len(book)
    if n<2*block:
        raise ValueError('Ventana insuficiente para el bootstrap')
    prefix=[[0.] for _ in range(2)]
    for acc,series in zip(prefix,(book,passive)):
        for row in series:
            acc.append(acc[-1]+math.log1p(row['ret']))
    rng=random.Random(97531)
    dist=[]
    for _ in range(draws):
        sums=[0.,0.]
        for offset in range(0,n,block):
            length=min(block,n-offset)
            j=rng.randrange(n-length+1)
            for k,acc in enumerate(prefix):
                sums[k]+=acc[j+length]-acc[j]
        dist.append(math.exp(252*sums[0]/n)-math.exp(252*sums[1]/n))
    dist.sort()
    return [dist[int(.025*draws)],dist[int(.975*draws)]]


def _path_metrics(rets, block_years=252.):
    """CAGR anualizado y dd MTM de una curva reconstruida a partir de retornos diarios.

    La curva se normaliza a 1.0 inicial; el dd es mark-to-market al cierre sobre el pico vigente.
    Devuelve (cagr, dd) o (None, None) si la curva es inválida.
    """
    n = len(rets)
    if n < 2:
        return None, None
    eq = 1.0
    peak = 1.0
    dd = 0.0
    for r in rets:
        eq *= (1.0 + r)
        if eq <= 0:
            return None, None
        if eq > peak:
            peak = eq
        d = 1.0 - eq/peak
        if d > dd:
            dd = d
    years = n/block_years
    if years <= 0 or eq <= 0:
        return None, None
    cagr = eq**(1.0/years) - 1.0
    return cagr, dd


def calmar_interval(book_a, book_b, draws=1000, block=21):
    """IC pareado de bloques del EXCESO de Calmar (A − B) y del exceso de reducción de dd (B − A).

    Diseño preregistrado para probar si un overlay mejora el Calmar de una estrategia base:
      * Moving-block PAREADO: se remuestrean los MISMOS bloques de `block` sesiones para ambas
        series, preservando la correlación cross-series (alta cuando overlay ≈ base).
      * Para cada draw se RECONSTRUYE la curva de equity completa a partir de los retornos
        remuestreados y se recalculan CAGR y dd MTM de cada curva. Esto respeta la dependencia
        de trayectoria del drawdown (a diferencia de promediar dd por bloques).
      * Se reportan dos intervalos:
          - calmar_excess = Calmar(A) − Calmar(B): positivo significa que A tiene mejor Calmar.
          - dd_reduction  = dd(B) − dd(A):     positivo significa que A reduce el drawdown.
    book_a y book_b son listas de filas con 'ret' (y opcionalmente 'date'); deben tener las
    mismas sesiones en el mismo orden. Semilla fija 97531, igual que excess_interval.

    Limitación honesta: el dd remuestreado puede subestimar drawdowns extremos si un bloque
    contiene toda la caída; el block=21 mitiga esto al preservar estructura de corto plazo, pero
    no es una garantía. Úsese como diagnóstico complementario, no como prueba única.
    """
    if [r['date'] for r in book_a] != [r['date'] for r in book_b]:
        raise ValueError('El bootstrap requiere las mismas sesiones')
    n = len(book_a)
    if n < 2*block:
        raise ValueError('Ventana insuficiente para el bootstrap')
    rets_a = [r['ret'] for r in book_a]
    rets_b = [r['ret'] for r in book_b]
    rng = random.Random(97531)
    calmar_excess, dd_reduction = [], []
    for _ in range(draws):
        # Remuestrear los mismos bloques para ambas series (pareado).
        idx_a, idx_b = [], []
        for offset in range(0, n, block):
            length = min(block, n-offset)
            j = rng.randrange(n-length+1)
            idx_a.extend(range(j, j+length))
            idx_b.extend(range(j, j+length))  # mismos índices -> pareado
        ra = [rets_a[i] for i in idx_a]
        rb = [rets_b[i] for i in idx_b]
        ca, dda = _path_metrics(ra)
        cb, ddb = _path_metrics(rb)
        if ca is None or cb is None:
            continue
        # Calmar con dd protegido contra cero. Si una curva no tiene drawdown (dda~0), su Calmar
        # es infinito en teoría; para que el exceso sea finito y interpretable se usa un piso de
        # dd de 1e-4 (≈1 pb), convención declarada. Esto evita inf-inf=nan cuando ambas curvas
        # son planas y preserva el orden cuando sólo una tiene drawdown real.
        DD_FLOOR = 1e-4
        cal_a = ca/max(dda, DD_FLOOR)
        cal_b = cb/max(ddb, DD_FLOOR)
        calmar_excess.append(cal_a - cal_b)
        dd_reduction.append(ddb - dda)
    if not calmar_excess:
        raise ValueError('Ningún draw válido en el bootstrap')
    calmar_excess.sort(); dd_reduction.sort()
    m = len(calmar_excess)
    return dict(
        calmar_ci=[calmar_excess[int(.025*m)], calmar_excess[int(.975*m)]],
        calmar_significativo=bool(calmar_excess[int(.025*m)] > 0),
        dd_reduction_ci=[dd_reduction[int(.025*m)], dd_reduction[int(.975*m)]],
        dd_reduction_significativo=bool(dd_reduction[int(.025*m)] > 0),
        draws=m)
