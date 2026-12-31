import unittest
from datetime import datetime, timedelta, timezone
from routewise.multimodal import Mode
from routewise.option_previews import OptionPreview
from routewise.journey_preferences import TravelPreferences
from routewise.provider_coordinator import ExecutionReport, QueryOutcome
from routewise.provider_query_planner import ProviderQuery
from routewise.inventory_route_integration import build_routes_from_inventory, InventoryIntegrationError

IST=timezone(timedelta(hours=5,minutes=30))
T=datetime(2027,1,5,6,tzinfo=IST)

def leg(mode, ref, a, b, start, end, fare, availability='AVAILABLE'):
    return OptionPreview(mode,'TEST',ref,a,b,T+timedelta(hours=start),
                         T+timedelta(hours=end),fare,T-timedelta(days=1),
                         availability_status=availability)

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.bus=leg(Mode.BUS,'BUS1','A','B',0,2,70000)
        self.train=leg(Mode.TRAIN,'TRAIN1','B','D',5,11,100000)
        self.flight=leg(Mode.FLIGHT,'FLIGHT1','A','D',1,4,350000)
        q=ProviderQuery('FLIGHT','A','D',T.date(),False)
        self.ok=(QueryOutcome(q,'OK','kiwi',1),)

    def report(self, inventory, outcomes=None, skipped=0, failed=0, truncated=False):
        return ExecutionReport(tuple(inventory), self.ok if outcomes is None else outcomes,
                               1,skipped,failed,truncated)

    def build(self, report, **kwargs):
        return build_routes_from_inventory(report,origin_stop='A',destination_stop='D',**kwargs)

    def test_cheapest_mixed_route(self):
        result=self.build(self.report((self.bus,self.train,self.flight)))
        self.assertEqual(tuple(x.service_id for x in result.routes[0].legs),('BUS1','TRAIN1'))
        self.assertEqual(result.routes[0].total_fare_paise,170000)

    def test_fastest_direct(self):
        result=self.build(self.report((self.bus,self.train,self.flight)),preferences=TravelPreferences(priority='FASTEST'))
        self.assertEqual(result.routes[0].legs[0].service_id,'FLIGHT1')

    def test_waitlist_excluded(self):
        wl=leg(Mode.TRAIN,'WL','B','D',5,11,1000,'WL')
        result=self.build(self.report((self.bus,wl,self.flight)))
        self.assertEqual(len(result.routes),1)
        self.assertEqual(result.routes[0].legs[0].service_id,'FLIGHT1')

    def test_no_inventory(self):
        self.assertEqual(self.build(self.report(())).routes,())

    def test_bad_inventory_rejected(self):
        with self.assertRaises(InventoryIntegrationError):
            self.build(self.report(('fake offer',)))

    def test_failed_provider_preserved(self):
        result=self.build(self.report((self.flight,),failed=1))
        self.assertFalse(result.search_complete)
        self.assertIn('PROVIDER_FAILURE',result.incomplete_reasons)

    def test_skipped_provider_preserved(self):
        result=self.build(self.report((self.flight,),skipped=1))
        self.assertIn('PROVIDER_SKIPPED',result.incomplete_reasons)

    def test_truncation_preserved(self):
        result=self.build(self.report((self.flight,),truncated=True))
        self.assertIn('SEARCH_TRUNCATED',result.incomplete_reasons)

    def test_no_outcomes_incomplete(self):
        result=self.build(self.report((),outcomes=()))
        self.assertFalse(result.search_complete)

    def test_no_booking_claim(self):
        result=self.build(self.report((self.flight,)))
        self.assertFalse(result.verified_itinerary)
        self.assertFalse(result.booking_guaranteed)
        self.assertFalse(result.routes[0].booking_guaranteed)

    def test_budget_filter(self):
        result=self.build(self.report((self.flight,)),preferences=TravelPreferences(max_fare_paise=200000))
        self.assertEqual(result.routes,())

    def test_impossible_connection(self):
        late=leg(Mode.TRAIN,'LATE','B','D',1,6,50000)
        result=self.build(self.report((self.bus,late)))
        self.assertEqual(result.routes,())

    def test_missing_transfer_not_invented(self):
        bus=leg(Mode.BUS,'BUS2','A','B Bus Stand',0,2,1000)
        train=leg(Mode.TRAIN,'TRAIN2','B Railway Station','D',5,10,1000)
        result=self.build(self.report((bus,train)))
        self.assertEqual(result.routes,())

    def test_invalid_limit(self):
        with self.assertRaises(InventoryIntegrationError):
            self.build(self.report((self.flight,)),max_results=0)


if __name__ == '__main__':
    unittest.main()
