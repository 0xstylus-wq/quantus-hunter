import math
import unittest
from unittest.mock import patch
from datetime import date, timedelta

import engine
from lab.portfolio import simulate
from lab.market import normalize
from mine_short import run_short_strategy


def bars(prices):
    return [dict(date=str(date(2010,1,1)+timedelta(days=i)),o=c,h=c,l=c,c=c)
            for i,c in enumerate(prices)]


class Motor(unittest.TestCase):
    def test_final_and_leverage(self):
        rows = bars([100]*32)
        rows[30].update(o=98,l=98)
        rows[31].update(c=80,l=80)
        rule = dict(universe=['X'],setup=dict(kind='gap_down',pct=1),
                    exit=dict(kind='max_hold',days=5),sl=dict(mode='pct',v=20))
        for leverage, fee in [(1,0),(2,.001)]:
            result = engine.run_strategy(dict(rule,leverage=leverage),{'X':rows},fee)['X']
            self.assertAlmostEqual(result['dd'],-result['ret_net'])
            self.assertAlmostEqual(result['ret_net'],100*leverage*(.8*(1-fee)**2-1))

    def test_sma_order(self):
        rows = bars([100]*30+[90,100,100])
        rows[-1].update(l=10)
        rule = dict(universe=['X'],setup=dict(kind='close_below_sma',n=5),
                    exit=dict(kind='above_sma',n=2),sl=dict(mode='pct',v=20))
        trades = engine.run_trades_detailed(rule,{'X':rows})[0]['X']
        self.assertEqual([(t['reason'],t['px_out']) for t in trades],[('EXIT',100)])

    def test_short(self):
        rows = bars([99]*30+[100,100,80])
        rule = dict(universe=['X'],setup=dict(kind='higher_closes',k=1),exit=dict(kind='max_hold',days=1))
        self.assertAlmostEqual(run_short_strategy(rule,{'X':rows},0)['X']['ret_net'],20)

    def test_momentum_fills_at_open(self):
        data = {'X':bars([100,101,103,110])}
        rule = dict(kind='momentum',lookback=2,skip=0,every=21,top=1)
        plain = simulate(data,rule,fee=0)
        data['X'][-1].update(o=100,l=100)
        changed = simulate(data,rule,fee=0)
        self.assertAlmostEqual(plain[-1]['equity'],1)
        self.assertAlmostEqual(changed[-1]['equity'],1.1)
        self.assertLess(changed[-1]['fills'][0]['signal'],changed[-1]['date'])

    def test_adjustment_revision(self):
        timestamps = [1609770600,1609857000]
        payload = dict(meta=dict(symbol='X',dataGranularity='1d',exchangeTimezoneName='America/New_York'),
                       timestamp=timestamps,indicators=dict(quote=[dict(open=[100,99],high=[100,99],
                       low=[100,99],close=[100,99])],adjclose=[dict(adjclose=[99,99])]),
                       events=dict(dividends={'d':dict(date=timestamps[-1],amount=1)}))
        rows, events = normalize('X',payload,'2021-01-05')
        self.assertEqual(rows[0][-1],rows[-1][-1])
        payload['events'] = {}
        with self.assertRaises(ValueError):
            normalize('X',payload,'2021-01-05')
