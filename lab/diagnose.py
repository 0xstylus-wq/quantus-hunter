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
