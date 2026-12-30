import unittest
from routewise.providers.rail_schedule import RailSchedule,RailStop
from routewise.rail_candidate_discovery import discover_pairs,DiscoveryLimits,run_discovered_rail_journey
from routewise.providers.rail_compare import RailComparison

def schedule(number,*codes,cached=False):
    stops=tuple(RailStop(i+1,code,code,i*60 if i else None,i*60 if i<len(codes)-1 else None,i*100)
                for i,code in enumerate(codes))
    return RailSchedule(number,number,codes[0],codes[-1],('Mon',),stops,cached)
A=schedule('12557','NKE','ANVT')
B=schedule('11002','ANVT','CSMT')
D=schedule('11020','NKE','CSMT')
class DiscoveryTests(unittest.TestCase):
    def test_hub(self):
        result=discover_pairs([A,B,D],'NKE','CSMT')
        self.assertEqual(result.hubs,('ANVT',))
        self.assertEqual(result.pairs,(('NKE','CSMT'),('NKE','ANVT'),('ANVT','CSMT')))
    def test_no_hub(self):
        result=discover_pairs([D],'NKE','CSMT')
        self.assertEqual(result.pairs,(('NKE','CSMT'),))
    def test_cached_ignored(self):
        result=discover_pairs([A,schedule('11002','ANVT','CSMT',cached=True)],'NKE','CSMT')
        self.assertEqual(result.hubs,())
        self.assertTrue(result.incomplete)
    def test_pair_cap(self):
        result=discover_pairs([A,B],'NKE','CSMT',limits=DiscoveryLimits(max_pairs=1))
        self.assertEqual(result.pairs,(('NKE','CSMT'),))
        self.assertTrue(result.incomplete)
    def test_schedule_budget(self):
        with self.assertRaises(ValueError):discover_pairs([A,B],'NKE','CSMT',limits=DiscoveryLimits(max_schedules=1))
    def test_wrapper_uses_pairs(self):
        seen=[]
        def comparator(planner,search_id,**kw):
            seen.append((kw['origin'],kw['destination'],kw['fetch_cancellation']))
            return RailComparison((),(),False,0)
        result=run_discovered_rail_journey(None,'s',origin='NKE',destination='CSMT',travel_date='2026-11-21',
                                           schedules=[A,B],comparator=comparator)
        self.assertEqual(len(seen),3)
        self.assertTrue(all(x[2] for x in seen))
        self.assertEqual(result['discovered_hubs'],('ANVT',))
        self.assertFalse(result['live_verified'])
