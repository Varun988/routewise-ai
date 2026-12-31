import unittest
from datetime import date,datetime,timedelta,timezone
from routewise.graph_discovery import NetworkEdge
from routewise.provider_guard import ProviderGuard,GuardPolicy
from routewise.journey_preferences import TravelPreferences
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.search_pipeline import search_known_network

IST=timezone(timedelta(hours=5,minutes=30))
DAY=date(2027,1,5)
T=datetime(2027,1,5,6,tzinfo=IST)

def flight(a,b,dep,arr,fare):
    return OptionPreview(Mode.FLIGHT,'MOCK','AI123',a,b,T+timedelta(hours=dep),
                         T+timedelta(hours=arr),fare,T-timedelta(hours=3),
                         availability_status='UNKNOWN')

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.guard=ProviderGuard({'kiwi':GuardPolicy(max_calls_per_session=20,
                                 max_calls_per_window=20)},enabled=True)
        self.edges=[NetworkEdge('Bangalore','Delhi','FLIGHT',900000,150),
                    NetworkEdge('Bangalore','Mumbai','FLIGHT',250000,100),
                    NetworkEdge('Mumbai','Delhi','FLIGHT',250000,110)]

    def run_pipeline(self, **kw):
        def mock(**args):
            key=(args['origin'],args['destination'])
            data={('BLR','DEL'):[flight('Bangalore','Delhi',1,4,900000)],
                  ('BLR','BOM'):[flight('Bangalore','Mumbai',0,2,200000)],
                  ('BOM','DEL'):[flight('Mumbai','Delhi',5,8,220000)]}
            return data.get(key,())
        return search_known_network(self.edges,origin='Bangalore',destination='Delhi',
                                    journey_date=DAY,guard=self.guard,
                                    flight_search=mock,**kw)

    def test_cheapest_connection(self):
        result=self.run_pipeline()
        self.assertEqual(len(result.route_report.routes[0].legs),2)
        self.assertEqual(result.route_report.routes[0].total_fare_paise,420000)

    def test_fastest_direct(self):
        result=self.run_pipeline(preferences=TravelPreferences(priority='FASTEST'))
        self.assertEqual(len(result.route_report.routes[0].legs),1)

    def test_budget_filters(self):
        result=self.run_pipeline(preferences=TravelPreferences(max_fare_paise=300000))
        self.assertEqual(result.route_report.routes,())

    def test_query_budget_preserved(self):
        result=self.run_pipeline(max_queries=1)
        self.assertTrue(result.warnings)
        self.assertLessEqual(len(result.plan.queries),1)

    def test_execution_budget_preserved(self):
        result=self.run_pipeline(max_executions=1)
        self.assertIn('PROVIDER_SKIPPED',result.warnings)

    def test_missing_bus_provider(self):
        edges=[NetworkEdge('Bangalore','Delhi','BUS',10000,600)]
        result=search_known_network(edges,origin='Bangalore',destination='Delhi',
                                    journey_date=DAY,guard=self.guard)
        self.assertEqual(result.route_report.routes,())
        self.assertIn('PROVIDER_SKIPPED',result.warnings)

    def test_no_live_default(self):
        result=search_known_network(self.edges,origin='Bangalore',destination='Delhi',
                                    journey_date=DAY,guard=self.guard)
        self.assertTrue(result.execution.failed)

    def test_graph_limit(self):
        result=self.run_pipeline(max_expansions=1)
        self.assertIn('GRAPH_TRUNCATED',result.warnings)

    def test_no_booking_guarantee(self):
        result=self.run_pipeline()
        self.assertFalse(result.route_report.booking_guaranteed)
        self.assertFalse(result.route_report.routes[0].verified_itinerary)

    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            search_known_network(self.edges,origin='Bangalore',destination='Delhi',
                                 journey_date=datetime(2027,1,5),guard=self.guard)


if __name__=='__main__':
    unittest.main()
