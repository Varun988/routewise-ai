import tempfile
import unittest
from datetime import date
from routewise.sqlite_pipeline import initialize
from routewise.validated_pipeline import run_validated

DAY = date(2027, 1, 5)

class CandidatePoolV065Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name + '/graph.sqlite'
        initialize(self.path, DAY)

    def test_pool_larger_than_requested(self):
        r = run_validated(DAY, path=self.path, max_results=1)
        self.assertEqual(r['candidate_pool_limit'], 3)
        self.assertLessEqual(len(r['routes']), 1)
        self.assertGreaterEqual(r['candidate_count'], 1)

    def test_waitlist_fallback(self):
        r = run_validated(DAY, path=self.path, max_results=1,
                          status_overrides={('train', 'ADI-NZM'): 'GNWL/8'})
        self.assertEqual(len(r['routes']), 1)
        self.assertNotEqual(r['routes'][0]['total_fare_inr'], 2540)
        self.assertGreaterEqual(len(r['rejected_routes']), 1)

    def test_capped_pool(self):
        r = run_validated(DAY, path=self.path, max_results=20)
        self.assertEqual(r['candidate_pool_limit'], 50)
        self.assertLessEqual(len(r['routes']), 20)

    def test_invalid_settings(self):
        with self.assertRaises(ValueError):
            run_validated(DAY, path=self.path, candidate_multiplier=0)
        with self.assertRaises(ValueError):
            run_validated(DAY, path=self.path, max_results=0)

if __name__ == '__main__':
    unittest.main()
