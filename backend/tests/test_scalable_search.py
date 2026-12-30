import unittest
from datetime import date
from routewise.terminal_planner import fixtures
from routewise.scalable_search import TransportGraph,SearchLimits,search,generate_services
class ScalableSearchTests(unittest.TestCase):
 def setUp(self):self.graph=TransportGraph(fixtures(date(2027,1,5)))
 def test_cheapest_small_fixture(self):
  r=search(self.graph,limits=SearchLimits(max_results=10,max_expansions=5000))
  self.assertEqual(r['routes'][0]['total_fare_inr'],2540)
 def test_budget(self):
  r=search(self.graph,limits=SearchLimits(max_expansions=2))
  self.assertLessEqual(r['expanded_states'],2)
 def test_local_transfer(self):
  r=search(self.graph,limits=SearchLimits(max_expansions=5000,max_results=10))
  bus=next(x for x in r['routes'] if any(l.get('service_id')=='ADI-JAI' for l in x['legs']))
  self.assertEqual(bus['total_fare_inr'],2840)
 def test_synthetic_generator(self):
  a=generate_services(100,seed=12);b=generate_services(100,seed=12)
  self.assertEqual(a,b)
