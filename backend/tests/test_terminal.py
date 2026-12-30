import unittest
from datetime import date
from fastapi.testclient import TestClient
from routewise.terminal_planner import search
from routewise.api.main import app
class TerminalTests(unittest.TestCase):
 def setUp(self):self.routes=search(date(2027,1,5))
 def test_cheapest(self):self.assertEqual(self.routes[0]['total_fare_inr'],2540)
 def test_bus_local_cost(self):
  r=next(x for x in self.routes if any(l.get('service_id')=='ADI-JAI' for l in x['legs']))
  self.assertEqual(r['total_fare_inr'],2840)
  self.assertEqual(sum(l['kind']=='LOCAL_TRANSFER' for l in r['legs']),2)
 def test_flight_terminals(self):
  r=next(x for x in self.routes if x['legs'][0]['mode']=='flight')
  self.assertEqual(r['legs'][0]['origin_terminal'],'BLR-AIR')
  self.assertEqual(r['legs'][-1]['destination_terminal'],'DEL-AIR')
 def test_no_waitlist(self):self.assertFalse(any(l.get('service_id')=='DIRECT' for r in self.routes for l in r['legs']))
 def test_endpoint(self):
  r=TestClient(app).post('/api/v1/search-terminal',json={'origin_city':'BLR','destination_city':'DEL','departure_date':'2027-01-05'})
  self.assertEqual(r.status_code,200)
  self.assertEqual(r.json()['routes'][0]['total_fare_inr'],2540)
