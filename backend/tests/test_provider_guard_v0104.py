import unittest
from datetime import date
from routewise.provider_query_planner import ProviderQuery
from routewise.provider_guard import ProviderGuard, GuardPolicy, GuardError


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.time = [100.0]
        self.p = GuardPolicy(max_calls_per_window=2, window_seconds=10,
                             cache_ttl_seconds=5, failure_threshold=2,
                             cooldown_seconds=20, max_calls_per_session=3)
        self.guard = ProviderGuard({'kiwi': self.p, 'bus': self.p},
                                   enabled=True, clock=lambda: self.time[0])
        self.q = ProviderQuery('FLIGHT','blr','del',date(2027,1,5),False)
        self.q2 = ProviderQuery('FLIGHT','del','blr',date(2027,1,5),False)
        self.q3 = ProviderQuery('FLIGHT','bom','del',date(2027,1,5),False)

    def test_disabled_by_default(self):
        with self.assertRaises(GuardError):
            ProviderGuard({'kiwi': self.p}).run('kiwi', self.q, lambda q: 1)

    def test_cache_hit(self):
        calls = []
        def run(q):
            calls.append(q)
            return 123
        self.assertFalse(self.guard.run('kiwi', self.q, run).from_cache)
        self.assertTrue(self.guard.run('kiwi', self.q, run).from_cache)
        self.assertEqual(len(calls), 1)

    def test_cache_expires(self):
        self.guard.run('kiwi', self.q, lambda q: 1)
        self.time[0] += 6
        self.assertEqual(self.guard.run('kiwi', self.q, lambda q: 2).value, 2)

    def test_rate_limit(self):
        self.guard.run('kiwi', self.q, lambda q: 1)
        self.guard.run('kiwi', self.q2, lambda q: 2)
        with self.assertRaisesRegex(GuardError, 'Rate limit'):
            self.guard.run('kiwi', self.q3, lambda q: 3)

    def test_window_recovers(self):
        self.guard.run('kiwi', self.q, lambda q: 1)
        self.guard.run('kiwi', self.q2, lambda q: 2)
        self.time[0] += 10
        self.assertEqual(self.guard.run('kiwi', self.q3, lambda q: 3).value, 3)

    def test_session_budget(self):
        for q in (self.q,self.q2,self.q3):
            self.time[0] += 10
            self.guard.run('kiwi', q, lambda q: 1)
        self.time[0] += 10
        with self.assertRaisesRegex(GuardError, 'budget'):
            self.guard.run('kiwi', self.q, lambda q: 1)

    def test_failure_counts_toward_budget(self):
        with self.assertRaises(ValueError):
            self.guard.run('kiwi', self.q, lambda q: (_ for _ in ()).throw(ValueError()))
        self.assertEqual(self.guard.total['kiwi'], 1)

    def test_circuit_breaker(self):
        for q in (self.q, self.q2):
            with self.assertRaises(ValueError):
                self.guard.run('kiwi', q, lambda q: (_ for _ in ()).throw(ValueError()))
        with self.assertRaisesRegex(GuardError, 'Circuit open'):
            self.guard.run('kiwi', self.q3, lambda q: 1)

    def test_circuit_recovers(self):
        for q in (self.q, self.q2):
            with self.assertRaises(ValueError):
                self.guard.run('kiwi', q, lambda q: (_ for _ in ()).throw(ValueError()))
        self.time[0] += 20
        self.assertEqual(self.guard.run('kiwi', self.q3, lambda q: 3).value, 3)

    def test_providers_isolated(self):
        self.guard.run('kiwi', self.q, lambda q: 1)
        self.assertEqual(self.guard.run('bus', self.q, lambda q: 2).value, 2)

    def test_unknown_provider(self):
        with self.assertRaises(GuardError):
            self.guard.run('rail', self.q, lambda q: 1)

    def test_invalid_policy(self):
        with self.assertRaises(ValueError):
            GuardPolicy(max_calls_per_window=0)

    def test_invalid_query(self):
        with self.assertRaises(GuardError):
            self.guard.run('kiwi', object(), lambda q: 1)


if __name__ == '__main__':
    unittest.main()
