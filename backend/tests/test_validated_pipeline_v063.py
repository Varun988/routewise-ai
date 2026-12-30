import tempfile
import unittest
from datetime import date
from unittest.mock import patch
from fastapi.testclient import TestClient
from routewise.sqlite_pipeline import initialize
from routewise.validated_pipeline import run_validated
from routewise.api.main import app

DAY = date(2027, 1, 5)

class ValidatedPipelineV063Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = temp.name + '/graph.sqlite'
        initialize(self.path, DAY)

    def test_cheapest_and_all_modes(self):
        result = run_validated(DAY, path=self.path)
        self.assertEqual(result['data_mode'], 'SYNTHETIC')
        self.assertFalse(result['live_verified'])
        self.assertEqual(result['routes'][0]['total_fare_inr'], 2540)
        self.assertGreater(result['provider_calls']['train'], 0)
        self.assertGreater(result['provider_calls']['bus'], 0)
        self.assertGreater(result['provider_calls']['flight'], 0)

    def test_waitlist_excludes_entire_route(self):
        result = run_validated(DAY, path=self.path,
            status_overrides={('train', 'ADI-NZM'): 'GNWL/5'})
        self.assertTrue(all(not any(leg.get('service_id') == 'ADI-NZM' for leg in r['legs'])
                            for r in result['routes']))
        self.assertGreater(len(result['rejected_routes']), 0)

    def test_bus_unavailable_excludes_route(self):
        result = run_validated(DAY, path=self.path,
            status_overrides={('bus', 'ADI-JAI'): 'SOLD_OUT'})
        self.assertTrue(all(not any(leg.get('service_id') == 'ADI-JAI' for leg in r['legs'])
                            for r in result['routes']))

    def test_flight_unavailable_excludes_route(self):
        result = run_validated(DAY, path=self.path,
            status_overrides={('flight', 'BOM-DEL'): 'CANCELLED'})
        self.assertTrue(all(not any(leg.get('service_id') == 'BOM-DEL' for leg in r['legs'])
                            for r in result['routes']))

    def test_provider_budget_exhaustion(self):
        result = run_validated(DAY, path=self.path, provider_budget=0)
        self.assertEqual(result['validated_count'], 0)

    def test_new_endpoint(self):
        with patch.dict('os.environ', {'ROUTEWISE_GRAPH_DB': self.path}):
            response = TestClient(app).post('/api/v1/search-validated', json={
                'origin_city': 'BLR', 'destination_city': 'DEL',
                'departure_date': '2027-01-05'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['routes'][0]['total_fare_inr'], 2540)
        self.assertFalse(response.json()['live_verified'])

if __name__ == '__main__':
    unittest.main()
