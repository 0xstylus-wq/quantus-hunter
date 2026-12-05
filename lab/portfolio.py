"""Close signals, next-open execution and a self-financing daily book in total-return units."""
from bisect import bisect_left
from datetime import date
import math
from statistics import stdev


def simulate(data, rule, start=None, end=None, rates=None, fee=.0005, spread=.01):
    syms = tuple(data)
    series = {s:{r['date']:r for r in rows} for s,rows in data.items()}
    dates = sorted(set.union(*(set(v) for v in series.values())))
    rates = rates or {}
    rate_dates = sorted(rates)
    cash = peak = 1.
    shares = {s:0. for s in syms}
    history = {s:[] for s in syms}
    prev = {}
    book = []
    pending = None
    passive_units = {}
    passive_rets = []
    last_passive = None
    benchmark_started = False
    prev_date = None
    decision_date = None
    active = set()
    streak = 0
    prior_trend = None
    desired_trend = False
    for index, d in enumerate(dates):
        if end and d>end:
            break
        bars = {s:rs[d] for s,rs in series.items() if d in rs}
        if set(prev)-set(bars):
            raise ValueError(f'{d}: falta una rueda posterior al inicio de un ETF')
        trading = not start or d>=start
        dt_days = (date.fromisoformat(d)-date.fromisoformat(prev_date)).days if prev_date else 0
        if trading:
            old_equity = cash + sum(shares[s]*v for s,v in prev.items())
            rate = 0.
            if rates:
                pos = bisect_left(rate_dates, d)-1
                if pos<0 or (date.fromisoformat(d)-date.fromisoformat(rate_dates[pos])).days>7:
                    raise ValueError(f'{d}: falta tasa observada anterior')
                rate = rates[rate_dates[pos]]
            interest = max(cash,0)*rate*dt_days/360 if book else 0.
            funding = max(-cash,0)*(rate+spread)*dt_days/360 if book else 0.
            cash += interest-funding
            gap = {s:shares[s]*(r['o']-prev.get(s,r['o'])) for s,r in bars.items()}
            opening = cash + sum(shares[s]*r['o'] for s,r in bars.items())
            if opening<=0:
                raise ValueError(f'{d}: capital agotado')
            orders = []
            costs = 0.
            if pending is not None:
                # Solve for target weights on post-fee equity (cash-neutral at 1x).
                equity = opening
                for _ in range(10):
                    notionals = {s:pending.get(s,0)*equity-shares[s]*r['o'] for s,r in bars.items()}
                    equity = opening - fee*sum(abs(v) for v in notionals.values())
                for s,amount in notionals.items():
                    if abs(amount)<1e-12:
                        continue
                    px = bars[s]['o']
                    qty = amount/px
                    cost = abs(amount)*fee
                    orders.append(dict(signal=decision_date, symbol=s, quantity=qty, price=px, fee=cost))
                    shares[s] += qty
                    cash -= amount+cost
                    costs += cost
            intra = {s:shares[s]*(r['c']-r['o']) for s,r in bars.items()}
            position = {s:q for s,q in shares.items() if abs(q)>1e-12}
            equity = cash + sum(shares[s]*r['c'] for s,r in bars.items())
            if equity<=0 or not math.isclose(equity-old_equity,sum(gap.values())+sum(intra.values())+interest-funding-costs,abs_tol=1e-9*max(1,equity)):
                raise ValueError(f'{d}: patrimonio insolvente o sin conciliar')
            peak = max(peak,equity)
            book.append(dict(date=d, cash=cash, positions=position, fills=orders, equity=equity,
                             overnight=gap,intraday=intra,interest=interest,financing=funding,costs=costs,
                             exposure=(equity-cash)/equity,drawdown=1-equity/peak,ret=equity/old_equity-1))
        # All changes below use only this close, for the following open.
        for s,r in bars.items():
            history[s].append(r['c'])
        prev_for_gap = prev
        prev = {s:r['c'] for s,r in bars.items()}
        decision_date,prev_date = d,d
        kind = rule['kind']
        target = None
        if kind=='cross':
            s, = syms
            h = history[s]
            fast,slow = rule['fast'],rule['slow']
            if len(h)>=slow:
                up = sum(h[-fast:])/fast > sum(h[-slow:])/slow
                streak = streak+1 if up==prior_trend else 1
                # A crossing strategy starts flat until the first observed transition.
                if prior_trend is not None and up!=prior_trend:
                    active = {s} if up else set()
                if streak>=rule.get('confirm',1):
                    desired_trend = bool(active)
                prior_trend = up
                if not book or desired_trend != bool(shares[s]>1e-12):
                    target = {s:1.} if desired_trend else {}
        elif kind=='momentum':
            lb,skip = rule['lookback'],rule['skip']
            # Anchor monthly cadence to the first common bar of the original universe.
            eligible = {s:h for s,h in history.items() if len(h)>lb+skip}
            if eligible and (index-lb-skip)%rule['every']==0:
                scores = {s:h[-1-skip]/h[-1-skip-lb]-1 for s,h in eligible.items()}
                ranked = sorted(scores,key=lambda s:-scores[s])[:rule['top']]
                chosen = [s for s in ranked if scores[s]>0 or not rule.get('absolute',True)]
                target = {s:1/len(chosen) for s in chosen}
                active = set(chosen)
            elif not book:
                target = {s:1/len(active) for s in active}
        elif kind in ('passive','risk'):
            # Maintain a passive index with one reserved cash sleeve per ETF until inception.
            # At the first evaluation open the passive comparator allocates equally.
            # Its risk overlay inherits that same starting composition; pre-window
            # index history is used solely to estimate the initial volatility.
            if trading and not benchmark_started:
                if last_passive is None:
                    last_passive = 1.
                old_value = last_passive
                if prev_for_gap:
                    old_value += sum(passive_units.get(s,0)*(bars[s]['o']-px)
                                     for s,px in prev_for_gap.items())
                passive_units = {s:old_value/len(syms)/r['o'] for s,r in bars.items()}
                benchmark_started = True
            for s,r in bars.items():
                passive_units.setdefault(s,1/len(syms)/r['c'])
            value = sum(passive_units[s]*prev[s] for s in bars)+(len(syms)-len(bars))/len(syms)
            if last_passive is not None:
                passive_rets.append(value/last_passive-1)
            last_passive = value
            weights = {s:passive_units[s]*prev[s]/value for s in bars}
            if kind=='risk':
                v = stdev(passive_rets[-21:])*math.sqrt(252) if len(passive_rets)>=21 else 0
                scale = min(2,rule.get('target_vol',.12)/v) if v>0 else 0
                target = {s:w*scale for s,w in weights.items()}
            elif not book or set(bars)!=active or not any(shares.values()):
                target = {s:1/len(syms) for s in bars}
            active = set(bars)
        else:
            raise ValueError(kind)
        pending = target
    return book


def metrics(book):
    if not book:
        raise ValueError('Ventana sin sesiones')
    equity = book[-1]['equity']
    return dict(cagr=equity**(252/len(book))-1, dd=max(row['drawdown'] for row in book),
                final=equity, costs=sum(row['costs'] for row in book),
                financing=sum(row['financing'] for row in book),
                fills=sum(len(row['fills']) for row in book))
