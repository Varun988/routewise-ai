import unittest
from datetime import date
from routewise.provider_query_planner import ProviderQuery, QueryPlan
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_coordinator import execute_query_plan


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.d = date(2027,1,5)
        self.flight = ProviderQuery('FLIGHT','Bangalore','Delhi',self.d,False)
        self.bus = ProviderQuery('BUS','Bangalore','Delhi',self.d,False)
        self.train = ProviderQuery('TRAIN','Bangalore','Delhi',self.d,False)
        self.guard = ProviderGuard({'kiwi': GuardPolicy(max_calls_per_session=10)}, enabled=True)

    def plan(self, *queries, truncated=False):
        return QueryPlan(tuple(queries), (), 0, truncated, 20)

    def test_flight_result(self):
        report = execute_query_plan(self.plan(self.flight), self.guard, flight_search=lambda **k: ['offer'])
        self.assertEqual(report.inventory, ('offer',))
        self.assertEqual(report.outcomes[0].status, 'OK')

    def test_bus_skipped(self):
        report = execute_query_plan(self.plan(self.bus), self.guard)
        self.assertEqual(report.inventory, ())
        self.assertEqual(report.outcomes[0].status, 'PROVIDER_UNAVAILABLE')

    def test_train_skipped(self):
        report = execute_query_plan(self.plan(self.train), self.guard)
        self.assertEqual(report.skipped, 1)

    def test_mixed(self):
        report = execute_query_plan(self.plan(self.bus,self.flight), self.guard, flight_search=lambda **k: ['offer'])
        self.assertEqual(report.attempted, 1)
        self.assertEqual(report.skipped, 1)

    def test_failure_is_reported(self):
        def fail(**kw):
            raise RuntimeError('provider secret message')
        report = execute_query_plan(self.plan(self.flight), self.guard, flight_search=fail)
        self.assertEqual(report.failed, 1)
        self.assertEqual(report.outcomes[0].error_type, 'RuntimeError')
        self.assertNotIn('secret', str(report))

    def test_live_disabled(self):
        report = execute_query_plan(self.plan(self.flight), self.guard)
        self.assertEqual(report.failed, 1)

    def test_budget(self):
        other = ProviderQuery('FLIGHT','Delhi','Mumbai',self.d,False)
        report = execute_query_plan(self.plan(self.flight,other), self.guard,
                                    flight_search=lambda **k: [], max_executions=1)
        self.assertEqual(report.attempted, 1)
        self.assertTrue(report.truncated)

    def test_duplicate(self):
        report = execute_query_plan(self.plan(self.flight,self.flight), self.guard,
                                    flight_search=lambda **k: [])
        self.assertEqual(report.attempted, 1)
        self.assertEqual(report.skipped, 1)

    def test_cache(self):
        calls=[]
        def fake(**kw):
            calls.append(kw)
            return []
        execute_query_plan(self.plan(self.flight), self.guard, flight_search=fake)
        report = execute_query_plan(self.plan(self.flight), self.guard, flight_search=fake)
        self.assertTrue(report.outcomes[0].from_cache)
        self.assertEqual(len(calls), 1)

    def test_plan_truncation(self):
        plan = self.plan(self.bus, truncated=True)
        report = execute_query_plan(plan, self.guard)
        self.assertTrue(plan.truncated)
        self.assertFalse(report.truncated)
        self.assertEqual(report.outcomes[0].status, 'PROVIDER_UNAVAILABLE')

    def test_empty(self):
        report = execute_query_plan(self.plan(), self.guard)
        self.assertEqual(report.outcomes, ())

    def test_invalid_budget(self):
        with self.assertRaises(ValueError):
            execute_query_plan(self.plan(), self.guard, max_executions=0)


if __name__ == '__main__':
    unittest.main()
