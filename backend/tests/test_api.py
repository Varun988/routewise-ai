import unittest
from fastapi.testclient import TestClient
from routewise.api.main import app
class TestApi(unittest.TestCase):
    def setUp(self): self.client = TestClient(app)
    def test_health(self):
        self.assertEqual(self.client.get('/api/v1/health').json()['status'],'ok')
    def test_search(self):
        r=self.client.post('/api/v1/search',json={'origin':'SBC','destination':'NZM','departure_date':'2027-01-05'})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['routes'][0]['total_fare_inr'],2540)
    def test_invalid(self):
        r=self.client.post('/api/v1/search',json={'origin':'SBC','destination':'SBC','departure_date':'2027-01-05'})
        self.assertEqual(r.status_code,422)
