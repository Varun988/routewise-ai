import unittest
import sqlite3
import tempfile
from datetime import date
from routewise.search_quality import benchmark
from routewise.graph_store import build_snapshot
class SearchQualityTests(unittest.TestCase):
 def test_budget(self):
  result=benchmark(api_budget=2)
  self.assertLessEqual(result['unique_inventory_lookups'],2)
 def test_baseline(self):
  result=benchmark(candidate_limit=4,api_budget=20)
  self.assertEqual(result['exhaustive_best_inr'],2540)
  self.assertEqual(result['regret_inr'],0)
 def test_misleading_estimates(self):
  result=benchmark(candidate_limit=1,api_budget=3,estimate_bias={'SBC-ADI':4000})
  self.assertGreater(result['regret_inr'],0)
 def test_sqlite_snapshot(self):
  with tempfile.TemporaryDirectory() as d:
   path=d+'/graph.sqlite'
   counts=build_snapshot(path,date(2027,1,5))
   self.assertEqual(counts['services'],9)
   with sqlite3.connect(path) as db:
    self.assertEqual(db.execute('SELECT COUNT(*) FROM terminals').fetchone()[0],10)
