import unittest
from datetime import datetime, timedelta, timezone
from routewise.multimodal import Mode
from routewise.option_previews import OptionPreview
from routewise.transfer_feasibility import LocalTransfer
from routewise.route_construction import construct_routes, RouteConstructionError

IST = timezone(timedelta(hours=5,minutes=30))
T = datetime(2027,1,5,10,tzinfo=IST)

def opt(mode, service, origin, destination, depart, arrive, fare, availability='UNCONFIRMED'):
    return OptionPreview(mode,'TEST_'+mode.value,service,origin,destination,depart,arrive,
                         fare,T-timedelta(days=1),availability_status=availability)

class RouteBuilderTests(unittest.TestCase):
    def setUp(self):
        self.train = opt(Mode.TRAIN,'TRAIN1','Bengaluru City','Mumbai Central',
                         T-timedelta(days=1),T,90000,'CONFIRMED')
        self.flight = opt(Mode.FLIGHT,'FLIGHT1','BOM','DEL',
                          T+timedelta(hours=5),T+timedelta(hours=7),250000)
        self.direct = opt(Mode.FLIGHT,'DIRECT','Bengaluru City','DEL',
                          T-timedelta(hours=1),T+timedelta(hours=2),400000)
        self.transfer = LocalTransfer('Mumbai Central','BOM',75,15000)

    def routes(self, **kw):
        return construct_routes([self.train,self.flight,self.direct],origin_stop='Bengaluru City',
            destination_stop='DEL',local_transfers=[self.transfer],**kw)

    def test_cheapest_combination(self):
        routes=self.routes()
        self.assertEqual(len(routes),2)
        self.assertEqual(routes[0].modes,('TRAIN','FLIGHT'))
        self.assertEqual(routes[0].total_fare_paise,355000)

    def test_fastest_direct(self):
        self.assertEqual(self.routes(priority='FASTEST')[0].modes,('FLIGHT',))

    def test_preserves_provenance(self):
        r=self.routes()[0]
        self.assertEqual(r.availability,('CONFIRMED','UNCONFIRMED'))
        self.assertEqual(r.provenance[0]['provider'],'TEST_TRAIN')
        self.assertFalse(r.verified_itinerary)
        self.assertFalse(r.booking_guaranteed)

    def test_missing_transfer_excludes_combination(self):
        r=construct_routes([self.train,self.flight,self.direct],origin_stop='Bengaluru City',destination_stop='DEL')
        self.assertEqual(len(r),1)
        self.assertEqual(r[0].modes,('FLIGHT',))

    def test_insufficient_time_excludes_connection(self):
        early=opt(Mode.FLIGHT,'EARLY','BOM','DEL',T+timedelta(hours=1),T+timedelta(hours=3),200000)
        r=construct_routes([self.train,early],origin_stop='Bengaluru City',destination_stop='DEL',local_transfers=[self.transfer])
        self.assertEqual(r,[])

    def test_transfer_cost_changes_ranking(self):
        expensive=LocalTransfer('Mumbai Central','BOM',75,80000)
        r=construct_routes([self.train,self.flight,self.direct],origin_stop='Bengaluru City',destination_stop='DEL',local_transfers=[expensive])
        self.assertEqual(r[0].modes,('FLIGHT',))

    def test_three_modes(self):
        bus=opt(Mode.BUS,'BUS1','Mumbai Central','Pune Bus Stand',T+timedelta(hours=2),T+timedelta(hours=5),20000)
        nextflight=opt(Mode.FLIGHT,'F2','PNQ','DEL',T+timedelta(hours=10),T+timedelta(hours=12),120000)
        transfer=LocalTransfer('Pune Bus Stand','PNQ',45,5000)
        r=construct_routes([self.train,bus,nextflight],origin_stop='Bengaluru City',destination_stop='DEL',
            local_transfers=[transfer],max_legs=3)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0].modes,('TRAIN','BUS','FLIGHT'))
        self.assertEqual(r[0].total_fare_paise,235000)

    def test_max_legs_blocks_route(self):
        self.assertEqual(construct_routes([self.train,self.flight],origin_stop='Bengaluru City',destination_stop='DEL',
            local_transfers=[self.transfer],max_legs=1),[])

    def test_overnight_duration(self):
        r=self.routes()[0]
        self.assertGreater(r.duration_minutes,24*60)

    def test_invalid_priority(self):
        with self.assertRaises(RouteConstructionError): self.routes(priority='BALANCED')

    def test_candidate_cap(self):
        with self.assertRaises(RouteConstructionError): self.routes(max_candidates=2)

    def test_no_inventory(self):
        self.assertEqual(construct_routes([],origin_stop='BLR',destination_stop='DEL'),[])

    def test_no_fabricated_verified_result(self):
        self.assertTrue(all(not r.verified_itinerary for r in self.routes()))

if __name__=='__main__': unittest.main()
