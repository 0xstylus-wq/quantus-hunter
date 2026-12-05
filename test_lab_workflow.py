import json
import tempfile
import unittest
from pathlib import Path
from lab.research import connect, reserve, freeze
from lab.market import verify, ROOT
from lab.diagnose import excess_interval
from lab.registry import inventory
from catalog import CATALOG


class Workflow(unittest.TestCase):
    def test_budget_and_lock(self):
        db=connect(':memory:')
        proposal=lambda n:dict(rule=dict(confirm=n),hypothesis='test',prediction='lower_turnover')
        reserve(db,'trend',1,[proposal(2),proposal(3),proposal(4)])
        reserve(db,'trend',1,[proposal(2)])
        with self.assertRaises(ValueError):
            reserve(db,'trend',1,[proposal(5)])
        self.assertEqual(db.execute('select count(*) from variants').fetchone()[0],3)
        freeze(db,'SPY',1,'2021',dict(id='first'))
        with self.assertRaises(ValueError):
            freeze(db,'SPY',1,'2021',dict(id='later'))
        db.close()

    def test_registry_and_snapshot(self):
        self.assertTrue(set(CATALOG)<=set(inventory()))
        for snap in (ROOT/'data/snapshots').iterdir():
            self.assertEqual(len(verify(snap)['symbols']),10)

    def test_bootstrap_dates(self):
        b=[dict(date=str(i),ret=.001) for i in range(50)]
        self.assertEqual(excess_interval(b,b),[0.,0.])
        with self.assertRaises(ValueError):
            excess_interval(b,b[::-1])
