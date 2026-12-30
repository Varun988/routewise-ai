import unittest
from datetime import date
from routewise.fixtures import fixtures
from routewise.planner import discover, rank

class Tests(unittest.TestCase):
    def setUp(self):
        self.services = fixtures(date(2027, 1, 5))
    def test_gujarat_detour_wins(self):
        routes, stats = rank(self.services, 'SBC', 'NZM')
        self.assertTrue(routes)
        self.assertEqual([x.id for x in routes[0].legs], ['SBC-ADI', 'ADI-NZM'])
        self.assertEqual(routes[0].total_fare, 2540)
        self.assertLessEqual(stats['unique_inventory_calls'], 25)
    def test_waitlist_excluded(self):
        routes, _ = rank(self.services, 'SBC', 'NZM')
        self.assertFalse(any('DIRECT' in [s.id for s in r.legs] for r in routes))
    def test_rac_optional(self):
        no, _ = rank(self.services, 'SBC', 'NZM', candidate_limit=30)
        yes, _ = rank(self.services, 'SBC', 'NZM', candidate_limit=30, allow_rac=True)
        self.assertFalse(any('HYD-NZM' in [s.id for s in r.legs] for r in no))
        self.assertTrue(any('HYD-NZM' in [s.id for s in r.legs] for r in yes))
    def test_short_transfer_rejected(self):
        routes = discover(self.services, 'SBC', 'NZM')
        self.assertFalse(any('ADI-NZM-TIGHT' in [s.id for s in r] for r in routes))
    def test_budget_enforced(self):
        _, stats = rank(self.services, 'SBC', 'NZM', budget=2)
        self.assertLessEqual(stats['unique_inventory_calls'], 2)
    def test_no_cycles(self):
        routes = discover(self.services, 'SBC', 'NZM')
        for route in routes:
            cities = [route[0].origin] + [s.destination for s in route]
            self.assertEqual(len(cities), len(set(cities)))
