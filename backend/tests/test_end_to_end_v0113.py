"""Offline synthetic end-to-end regression. No real fares, trains or buses."""
import unittest
from datetime import date, datetime, timezone, timedelta
from routewise.graph_discovery import NetworkEdge
from routewise.multimodal_search_pipeline import search_multimodal_known_network
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.journey_preferences import TravelPreferences

D=date(2027,1,20)
IST=timezone(timedelta(hours=5,minutes=30))
OBS=datetime(2027,1,19,12,tzinfo=IST)

def at(hour,day=20): return datetime(2027,1,day,hour,tzinfo=IST)

def preview(mode,service,origin,destination,depart,arrive,fare,status):
    return OptionPreview(mode=mode,provider='SYNTHETIC_TEST',service_id=service,
        origin_stop=origin,destination_stop=destination,departure=depart,
        arrival=arrive,fare_paise=fare,observed_at=OBS,
        availability_status=status,data_mode='SYNTHETIC_TEST',
        verified=False,booking_guaranteed=False)

EDGES=(
    NetworkEdge('delhi','mumbai','TRAIN',800000,900),
    NetworkEdge('delhi','ahmedabad','TRAIN',300000,420),
    NetworkEdge('ahmedabad','mumbai','BUS',200000,480),
)
DIRECT=preview(Mode.TRAIN,'DIRECT','delhi','mumbai',at(7),at(18),800000,'AVAILABLE')
FIRST=preview(Mode.TRAIN,'FIRST','delhi','ahmedabad',at(6),at(12),300000,'AVAILABLE')
SECOND=preview(Mode.BUS,'SECOND','ahmedabad','mumbai',at(15),at(22),200000,'UNCONFIRMED')

class EndToEndSyntheticTests(unittest.TestCase):
    def run_search(self, *, priority='CHEAPEST', first=FIRST, second=SECOND,
                   direct=DIRECT, rail_error=False):
        def rail_search(*,origin,destination,journey_date):
            if rail_error: raise RuntimeError('synthetic provider failure')
            if (origin,destination)==('delhi','mumbai'): return (direct,)
            if (origin,destination)==('delhi','ahmedabad'): return (first,)
            return ()
        def bus_search(*,origin,destination,journey_date):
            if (origin,destination)==('ahmedabad','mumbai'): return (second,)
            return ()
        guard=ProviderGuard({'rail':GuardPolicy(max_calls_per_window=10),
                             'bus':GuardPolicy(max_calls_per_window=10)},enabled=True)
        return search_multimodal_known_network(
            EDGES,origin='delhi',destination='mumbai',journey_date=D,
            guard=guard,rail_search=rail_search,bus_search=bus_search,
            preferences=TravelPreferences(priority=priority),max_paths=10)

    def test_cheapest_has_explicit_train_bus_legs(self):
        result=self.run_search()
        self.assertTrue(result.route_report.routes)
        best=result.route_report.routes[0]
        self.assertEqual(best.total_fare_paise,500000)
        self.assertEqual(best.modes,('TRAIN','BUS'))
        self.assertEqual([(x.origin_stop,x.destination_stop) for x in best.legs],
                         [('delhi','ahmedabad'),('ahmedabad','mumbai')])
        self.assertFalse(best.booking_guaranteed)

    def test_fastest_prefers_direct(self):
        result=self.run_search(priority='FASTEST')
        self.assertEqual(result.route_report.routes[0].modes,('TRAIN',))

    def test_waitlist_not_routed(self):
        wl=preview(Mode.TRAIN,'FIRST-WL','delhi','ahmedabad',at(6),at(12),300000,'WAITLIST')
        result=self.run_search(first=wl)
        self.assertTrue(result.route_report.routes)
        self.assertEqual(result.route_report.routes[0].modes,('TRAIN',))
        self.assertTrue(all('FIRST-WL' not in [x.service_id for x in r.legs]
                            for r in result.route_report.routes))

    def test_failed_rail_marks_search_incomplete(self):
        result=self.run_search(rail_error=True)
        self.assertFalse(result.complete_for_planned_search)
        self.assertIn('PROVIDER_FAILURE',result.warnings)

if __name__=='__main__': unittest.main()
