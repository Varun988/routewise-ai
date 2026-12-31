import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch
from routewise.multimodal_search_pipeline import search_multimodal_known_network
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.journey_preferences import TravelPreferences

D = date(2027,1,20)

class MultimodalPipelineTests(unittest.TestCase):
    def guard(self):
        return ProviderGuard({'rail':GuardPolicy(),'bus':GuardPolicy(),'kiwi':GuardPolicy()},enabled=False)

    def test_rejects_datetime(self):
        with self.assertRaises(ValueError):
            search_multimodal_known_network((),origin='A',destination='B',
                journey_date=datetime(2027,1,20),guard=self.guard())

    def test_requires_guard(self):
        with self.assertRaises(ValueError):
            search_multimodal_known_network((),origin='A',destination='B',
                journey_date=D,guard=None)

    def test_pipeline_connects_existing_stages(self):
        graph=SimpleNamespace(paths=(),truncated=False)
        plan=SimpleNamespace(truncated=False)
        execution=object()
        report=SimpleNamespace(incomplete_reasons=(),routes=())
        mod='routewise.multimodal_search_pipeline.'
        with patch(mod+'discover_paths',return_value=graph) as discover, \
             patch(mod+'plan_provider_queries',return_value=plan) as planner, \
             patch(mod+'execute_multimodal_plan',return_value=execution) as execute, \
             patch(mod+'build_routes_from_inventory',return_value=report) as build:
            result=search_multimodal_known_network((),origin='A',destination='B',
                journey_date=D,guard=self.guard(),
                rail_search=lambda **kw:(),bus_search=lambda **kw:())
        self.assertTrue(result.complete_for_planned_search)
        self.assertIs(result.execution,execution)
        self.assertIs(result.route_report,report)
        self.assertTrue(execute.called)
        self.assertTrue(build.called)
        self.assertTrue(planner.called)
        self.assertTrue(discover.called)

    def test_warnings_preserved(self):
        graph=SimpleNamespace(paths=(),truncated=True)
        plan=SimpleNamespace(truncated=True)
        report=SimpleNamespace(incomplete_reasons=('PROVIDER_FAILURE',),routes=())
        mod='routewise.multimodal_search_pipeline.'
        with patch(mod+'discover_paths',return_value=graph), \
             patch(mod+'plan_provider_queries',return_value=plan), \
             patch(mod+'execute_multimodal_plan',return_value=object()), \
             patch(mod+'build_routes_from_inventory',return_value=report):
            result=search_multimodal_known_network((),origin='A',destination='B',
                journey_date=D,guard=self.guard())
        self.assertFalse(result.complete_for_planned_search)
        self.assertEqual(result.warnings,('GRAPH_TRUNCATED','QUERY_PLAN_TRUNCATED','PROVIDER_FAILURE'))

if __name__=='__main__': unittest.main()
