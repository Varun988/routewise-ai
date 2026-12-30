import unittest
from fastapi.testclient import TestClient
from routewise.api.main import app

client = TestClient(app)
URL = '/api/v1/search-multimodal'
BASE = {'origin_city':'BLR','destination_city':'DEL',
        'departure_date':'2027-01-05'}

class MultimodalApiTests(unittest.TestCase):
    def test_cheapest_and_fastest(self):
        cheap = client.post(URL, json=BASE)
        fast = client.post(URL, json={**BASE, 'priority':'FASTEST'})
        self.assertEqual(cheap.status_code, 200)
        self.assertEqual(fast.status_code, 200)
        a, b = cheap.json(), fast.json()
        self.assertEqual(a['data_mode'], 'SYNTHETIC')
        self.assertFalse(a['live_verified'])
        self.assertTrue(a['routes'])
        self.assertTrue(b['routes'])
        self.assertLessEqual(a['routes'][0]['total_fare_inr'], b['routes'][0]['total_fare_inr'])
        self.assertLessEqual(b['routes'][0]['duration_minutes'], a['routes'][0]['duration_minutes'])

    def test_explicit_terminals_and_modes(self):
        response = client.post(URL, json=BASE)
        self.assertEqual(response.status_code, 200)
        for route in response.json()['routes']:
            self.assertEqual(route['total_fare_inr'], sum(x['fare_inr'] for x in route['legs']))
            for leg in route['legs']:
                self.assertIn('origin_terminal', leg)
                self.assertIn('destination_terminal', leg)
                self.assertIn('mode', leg)
                self.assertFalse(leg['live_verified'])

    def test_waitlist_not_returned(self):
        response = client.post(URL, json=BASE)
        self.assertEqual(response.status_code, 200)
        for route in response.json()['routes']:
            self.assertNotIn('WAITLIST', [x.get('status') for x in route['legs']])

    def test_invalid_city(self):
        response = client.post(URL, json={**BASE, 'origin_city':'XYZ'})
        self.assertEqual(response.status_code, 422)

    def test_invalid_priority(self):
        response = client.post(URL, json={**BASE, 'priority':'RANDOM'})
        self.assertEqual(response.status_code, 422)

    def test_result_limit(self):
        response = client.post(URL, json={**BASE, 'max_results':1})
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(response.json()['routes']), 1)

    def test_existing_endpoint_still_available(self):
        response = client.get('/api/v1/health')
        self.assertEqual(response.status_code, 200)

if __name__ == '__main__':
    unittest.main()
