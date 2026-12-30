import unittest
from datetime import datetime
from routewise.providers.rail_leg import RailLeg
from routewise.providers.rail_compare import RailComparison
from routewise.rail_journey_pipeline import run_rail_journey,RailPipelineLimits

def leg(number,a,b,dep,arr,fare):
    return RailLeg(number,a,b,datetime.fromisoformat(dep),datetime.fromisoformat(arr),fare,
                   '3A','GN','AVAILABLE-0042',False,False,False)
A=leg('12557','NKE','ANVT','2026-11-21T23:00','2026-11-22T05:00',1300)
B=leg('11002','ANVT','CSMT','2026-11-22T07:00','2026-11-23T07:00',900)
D=leg('11020','NKE','CSMT','2026-11-21T22:00','2026-11-23T06:00',2600)

class FakeCompare:
    def __init__(self, mapping):self.mapping=mapping;self.calls=[]
    def __call__(self,planner,search_id,**kw):
        self.calls.append(kw)
        journeys=self.mapping.get((kw['origin'],kw['destination']),())
        return RailComparison(tuple(journeys),(),False,4)

def run(fake,pairs):
    return run_rail_journey(None,'s',origin='NKE',destination='CSMT',travel_date='2026-11-21',
                            candidate_pairs=pairs,comparator=fake)

class RailJourneyPipelineTests(unittest.TestCase):
    def test_cheapest_connection(self):
        fake=FakeCompare({('NKE','ANVT'):[A],('ANVT','CSMT'):[B],('NKE','CSMT'):[D]})
        result=run(fake,[('NKE','ANVT'),('ANVT','CSMT'),('NKE','CSMT')])
        self.assertEqual(result['routes'][0]['total_fare_inr'],2200)
        self.assertEqual(result['provider_calls'],12)
        self.assertTrue(all(c['fetch_cancellation'] for c in fake.calls))
    def test_missing_connection(self):
        fake=FakeCompare({('NKE','ANVT'):[A]})
        self.assertEqual(run(fake,[('NKE','ANVT')])['routes'],[])
    def test_deduplicated_pairs(self):
        fake=FakeCompare({('NKE','CSMT'):[D]})
        result=run(fake,[('NKE','CSMT'),('NKE','CSMT')])
        self.assertEqual(result['candidate_pairs_checked'],1)
        self.assertEqual(len(fake.calls),1)
    def test_pair_budget(self):
        fake=FakeCompare({})
        with self.assertRaises(ValueError):
            run_rail_journey(None,'s',origin='NKE',destination='CSMT',travel_date='2026-11-21',
                             candidate_pairs=[('NKE','CSMT'),('ANVT','CSMT')],
                             limits=RailPipelineLimits(max_pairs=1),comparator=fake)
        self.assertEqual(fake.calls,[])
    def test_no_live_claim(self):
        fake=FakeCompare({('NKE','CSMT'):[D]})
        result=run(fake,[('NKE','CSMT')])
        self.assertFalse(result['live_verified'])
        self.assertFalse(result['optimality_guaranteed'])
    def test_incomplete_propagated(self):
        def failed(planner,search_id,**kw):return RailComparison((),(('search','unavailable'),),True,1)
        result=run_rail_journey(None,'s',origin='NKE',destination='CSMT',travel_date='2026-11-21',
                                candidate_pairs=[('NKE','CSMT')],comparator=failed)
        self.assertTrue(result['provider_incomplete'])
        self.assertFalse(result['routes'])
