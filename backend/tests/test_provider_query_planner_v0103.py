import unittest
from datetime import date, datetime
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.provider_query_planner import plan_provider_queries, QueryPlanError


def edge(a, b, mode='BUS', fare=100, duration=60):
    return NetworkEdge(a, b, mode, fare, duration)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2027, 1, 5)
        self.paths = discover_paths([
            edge('A','B'), edge('B','D','TRAIN'),
            edge('A','C'), edge('C','D','TRAIN'),
            edge('A','D','FLIGHT',900,90)], 'A', 'D').paths

    def test_queries_created(self):
        plan = plan_provider_queries(self.paths, self.day)
        self.assertTrue(plan.queries)
        self.assertEqual(len(plan.selected_paths), 3)

    def test_deduplication(self):
        plan = plan_provider_queries(self.paths + self.paths, self.day)
        self.assertEqual(len(plan.queries), len(set((q.mode,q.origin,q.destination,q.journey_date) for q in plan.queries)))

    def test_first_leg_exact_date(self):
        plan = plan_provider_queries(self.paths, self.day)
        self.assertTrue(all(q.journey_date == self.day for q in plan.queries if not q.tentative_date))

    def test_onward_date_window(self):
        plan = plan_provider_queries(self.paths, self.day)
        self.assertTrue(any(q.tentative_date and q.journey_date == date(2027,1,6) for q in plan.queries))

    def test_budget_never_exceeded(self):
        plan = plan_provider_queries(self.paths, self.day, max_queries=2)
        self.assertLessEqual(len(plan.queries), 2)
        self.assertTrue(plan.truncated)

    def test_all_or_nothing(self):
        plan = plan_provider_queries(self.paths, self.day, max_queries=1)
        self.assertTrue(all(len(p.edges) == 1 for p in plan.selected_paths))

    def test_path_cap(self):
        plan = plan_provider_queries(self.paths, self.day, max_paths=1)
        self.assertEqual(len(plan.selected_paths), 1)
        self.assertTrue(plan.truncated)

    def test_mode_filter(self):
        plan = plan_provider_queries(self.paths, self.day, supported_modes=('BUS','TRAIN'))
        self.assertTrue(all(q.mode != 'FLIGHT' for q in plan.queries))

    def test_zero_budget_rejected(self):
        with self.assertRaises(QueryPlanError):
            plan_provider_queries(self.paths, self.day, max_queries=0)

    def test_datetime_rejected(self):
        with self.assertRaises(QueryPlanError):
            plan_provider_queries(self.paths, datetime(2027,1,5))

    def test_invalid_offset_rejected(self):
        with self.assertRaises(QueryPlanError):
            plan_provider_queries(self.paths, self.day, onward_day_offsets=(-1,))

    def test_empty_paths(self):
        plan = plan_provider_queries([], self.day)
        self.assertEqual(plan.queries, ())

    def test_duplicate_offset(self):
        plan = plan_provider_queries(self.paths, self.day, onward_day_offsets=(0,0))
        self.assertEqual(len(plan.queries), len(set((q.mode,q.origin,q.destination,q.journey_date) for q in plan.queries)))


if __name__ == '__main__':
    unittest.main()
