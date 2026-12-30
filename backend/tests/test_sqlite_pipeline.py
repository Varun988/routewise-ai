import unittest
import tempfile
from datetime import date
from fastapi.testclient import TestClient
from routewise.sqlite_pipeline import initialize,run,load_graph
from routewise.api.main import app
from unittest.mock import patch
class SqlitePipelineTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.path=self.temp.name+'/graph.sqlite'
  initialize(self.path,date(2027,1,5))
 def test_load_and_search(self):
  result=run(date(2027,1,5),path=self.path,max_results=10)
  self.assertEqual(result['routes'][0]['total_fare_inr'],2540)
  self.assertGreater(result['expanded_states'],0)
 def test_date_mismatch(self):
  with self.assertRaises(ValueError):run(date(2027,1,6),path=self.path)
 def test_budget(self):
  result=run(date(2027,1,5),path=self.path,max_expansions=2)
  self.assertLessEqual(result['expanded_states'],2)
 def test_api(self):
  with patch.dict('os.environ',{'ROUTEWISE_GRAPH_DB':self.path}):
   response=TestClient(app).post('/api/v1/search-graph',json={'origin_city':'BLR','destination_city':'DEL','departure_date':'2027-01-05'})
  self.assertEqual(response.status_code,200)
  self.assertEqual(response.json()['routes'][0]['total_fare_inr'],2540)
