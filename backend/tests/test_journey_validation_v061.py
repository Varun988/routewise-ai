import unittest
from routewise.providers.models import RailQuery
from routewise.providers.mock_rail import MockRailProvider
from routewise.providers.budget import RequestBudget
from routewise.providers.cache import CachedRailClient
from routewise.providers.journey_validation import assess_journey, assess_routes

Q1 = RailQuery('10001', 'SBC', 'ADI', '2027-01-05', '3A')
Q2 = RailQuery('10002', 'ADI', 'NZM', '2027-01-06', '3A')
ROUTE = {'duration_minutes': 2340, 'legs': [
    {'kind': 'INTERCITY', 'mode': 'train', 'service_id': 'SBC-ADI', 'fare_inr': 1550},
    {'kind': 'INTERCITY', 'mode': 'train', 'service_id': 'ADI-NZM', 'fare_inr': 990}]}
MAP = {'SBC-ADI': Q1, 'ADI-NZM': Q2}

def client(status1='CNF', status2='CNF', budget=10):
    p = MockRailProvider({Q1: {'status': status1, 'fare_inr': 1000}, Q2: {'status': status2, 'fare_inr': 700}})
    return CachedRailClient(p, RequestBudget(budget))

class JourneyValidationTests(unittest.TestCase):
    def test_complete_journey_and_repricing(self):
        a = assess_journey(ROUTE, MAP, client())
        self.assertTrue(a.eligible)
        self.assertEqual(a.total_fare_inr, 1700)
        self.assertEqual(a.rail_legs_checked, 2)

    def test_second_leg_waitlist_excludes_whole_journey(self):
        a = assess_journey(ROUTE, MAP, client(status2='GNWL/7'), allow_rac=True)
        self.assertFalse(a.eligible)
        self.assertIsNone(a.total_fare_inr)

    def test_rac_requires_opt_in(self):
        self.assertFalse(assess_journey(ROUTE, MAP, client(status2='RAC/3')).eligible)
        self.assertTrue(assess_journey(ROUTE, MAP, client(status2='RAC/3'), allow_rac=True).eligible)

    def test_missing_mapping_fails_closed(self):
        a = assess_journey(ROUTE, {'SBC-ADI': Q1}, client())
        self.assertFalse(a.eligible)
        self.assertIn('no explicit railway query mapping', a.reasons[0])

    def test_budget_failure_fails_closed(self):
        a = assess_journey(ROUTE, MAP, client(budget=1))
        self.assertFalse(a.eligible)
        self.assertTrue(any('BudgetExceeded' in x for x in a.reasons))

    def test_nonrail_is_explicitly_unverified(self):
        mixed = {'duration_minutes': 200, 'legs': [ROUTE['legs'][0],
            {'kind': 'LOCAL_TRANSFER', 'mode': 'local', 'fare_inr': 100},
            {'kind': 'INTERCITY', 'mode': 'bus', 'fare_inr': 500}]}
        a = assess_journey(mixed, MAP, client())
        self.assertTrue(a.eligible)
        self.assertEqual(a.total_fare_inr, 1600)
        self.assertEqual(a.nonrail_intercity_legs_unverified, 1)

    def test_rank_and_rejections(self):
        r = assess_routes([ROUTE, {'legs': [dict(ROUTE['legs'][0])]}], MAP, client())
        self.assertEqual(len(r['eligible']), 2)
        self.assertEqual(r['eligible'][0].total_fare_inr, 1000)
        self.assertFalse(r['live_verified'])

if __name__ == '__main__':
    unittest.main()
