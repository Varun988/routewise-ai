import unittest
from datetime import datetime, timedelta, timezone
from routewise.providers.models import Availability, RailQuery
from routewise.providers.availability import normalize_status
from routewise.providers.mock_rail import MockRailProvider
from routewise.providers.base import ProviderError
from routewise.providers.budget import RequestBudget, BudgetExceeded
from routewise.providers.cache import CachedRailClient

Q = RailQuery('12345', 'NDLS', 'BCT', '2027-01-05', '3A')

class ProviderV06Tests(unittest.TestCase):
    def test_statuses(self):
        cases = {'CNF': Availability.CONFIRMED, 'AVAILABLE 12': Availability.CONFIRMED,
                 'RAC/4': Availability.RAC, 'GNWL/8': Availability.WAITLIST,
                 'WL 5': Availability.WAITLIST, 'AVAILABLE/WL 5': Availability.WAITLIST,
                 'NOT AVAILABLE': Availability.UNKNOWN, 'REGRET': Availability.UNKNOWN}
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_status(raw), expected)

    def test_rac_opt_in(self):
        quote = MockRailProvider({Q: {'status': 'RAC 4', 'fare_inr': 1234}}).quote(Q)
        self.assertFalse(quote.eligible())
        self.assertTrue(quote.eligible(allow_rac=True))
        self.assertEqual(quote.source_mode, 'MOCK')

    def test_waitlist_excluded(self):
        quote = MockRailProvider({Q: {'status': 'GNWL/5', 'fare_inr': 400}}).quote(Q)
        self.assertFalse(quote.eligible(allow_rac=True))

    def test_cache_and_budget(self):
        provider = MockRailProvider({Q: {'status': 'CNF', 'fare_inr': 500}})
        client = CachedRailClient(provider, RequestBudget(1), ttl_seconds=30)
        t = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.assertFalse(client.quote(Q, now=t).cache_hit)
        self.assertTrue(client.quote(Q, now=t + timedelta(seconds=10)).cache_hit)
        self.assertEqual(provider.calls, 1)
        with self.assertRaises(BudgetExceeded):
            client.quote(Q, now=t + timedelta(seconds=31))
        self.assertEqual(provider.calls, 1)

    def test_failed_lookup_uses_budget(self):
        client = CachedRailClient(MockRailProvider(), RequestBudget(1))
        with self.assertRaises(ProviderError):
            client.quote(Q)
        with self.assertRaises(BudgetExceeded):
            client.quote(Q)

    def test_bad_fare_and_date(self):
        with self.assertRaises(ProviderError):
            MockRailProvider({Q: {'fare_inr': -1}}).quote(Q)
        with self.assertRaises(ValueError):
            RailQuery('12345', 'NDLS', 'BCT', '2027-02-30', '3A')
