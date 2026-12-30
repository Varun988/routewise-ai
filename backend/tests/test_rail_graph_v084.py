import unittest
from datetime import datetime
from routewise.providers.rail_leg import RailLeg
from routewise.rail_graph import search_rail_legs,RailGraphLimits

def leg(number,a,b,dep,arr,fare,status='AVAILABLE-0042',cached=False):
    return RailLeg(number,a,b,datetime.fromisoformat(dep),datetime.fromisoformat(arr),fare,
                   '3A','GN',status,cached,False,False)
A=leg('12557','NKE','ANVT','2026-11-21T23:00','2026-11-22T05:00',1300)
B=leg('11002','ANVT','CSMT','2026-11-22T07:00','2026-11-23T07:00',900)
D=leg('11020','NKE','CSMT','2026-11-21T22:00','2026-11-23T06:00',2600)
class RailGraphTests(unittest.TestCase):
    def test_cheapest_connection(self):
        result=search_rail_legs([A,B,D],'NKE','CSMT')
        self.assertEqual(result['routes'][0]['total_fare_inr'],2200)
        self.assertEqual([x['train_number'] for x in result['routes'][0]['legs']],['12557','11002'])
    def test_transfer_buffer(self):
        result=search_rail_legs([A,B,D],'NKE','CSMT',limits=RailGraphLimits(min_connection_minutes=180))
        self.assertEqual(result['routes'][0]['total_fare_inr'],2600)
    def test_waitlist_excluded(self):
        wait=leg('12557','NKE','ANVT','2026-11-21T23:00','2026-11-22T05:00',100,'GNWL50')
        result=search_rail_legs([wait,B],'NKE','CSMT')
        self.assertEqual(result['routes'],[])
    def test_cached_excluded(self):
        result=search_rail_legs([leg('12557','NKE','ANVT','2026-11-21T23:00','2026-11-22T05:00',100,cached=True)],'NKE','ANVT')
        self.assertEqual(result['rejected_legs'],1)
    def test_unknown_station(self):
        self.assertEqual(len(search_rail_legs([A],'NKE','ANVT')['routes']),1)
    def test_bounded(self):
        result=search_rail_legs([A,B,D],'NKE','CSMT',limits=RailGraphLimits(max_expansions=1))
        self.assertFalse(result['complete'])
    def test_invalid_limits(self):
        with self.assertRaises(ValueError):search_rail_legs([A],'NKE','ANVT',limits=RailGraphLimits(max_legs=0))
    def test_no_live_claim(self):
        result=search_rail_legs([A],'NKE','ANVT')
        self.assertFalse(result['live_verified'])
        self.assertFalse(result['routes'][0]['legs'][0]['live_verified'])
