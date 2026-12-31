import unittest
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
from routewise.providers.preview_bridges import (
    rail_leg_to_preview, rail_comparison_to_previews, bus_seat_quote_to_preview, PreviewBridgeError)
from routewise.providers.rail_leg import RailLeg
from routewise.providers.rail_compare import RailComparison
from routewise.providers.abhibus_quote import BusSeatQuote
from routewise.multimodal import Mode

IST=ZoneInfo('Asia/Kolkata')
D=date(2027,1,5)
T=datetime(2027,1,5,10)
OBS=datetime(2027,1,4,tzinfo=timezone.utc)

def rail(status='AVAILABLE-12', fare_cached=False, availability_cached=False):
    return RailLeg('12345','NDLS','BCT',T,T+timedelta(hours=12),1200,'3A','GN',
                   status,False,fare_cached,availability_cached)

def bus():
    return BusSeatQuote('ref/2027-01-05/x','Operator',D,'L1',59745,'Gate 1','Bus Stand',
                        T.replace(tzinfo=IST), (T+timedelta(hours=8)).replace(tzinfo=IST),
                        True)

class BridgeTests(unittest.TestCase):
    def test_rail_ist(self):
        p=rail_leg_to_preview(rail(),observed_at=OBS)
        self.assertEqual(p.departure.utcoffset(),timedelta(hours=5,minutes=30))
        self.assertEqual(p.fare_paise,120000)

    def test_rail_availability(self):
        self.assertEqual(rail_leg_to_preview(rail(),observed_at=OBS).availability_status,'AVAILABLE')

    def test_rac_preserved(self):
        self.assertEqual(rail_leg_to_preview(rail('RAC 12'),observed_at=OBS).availability_status,'RAC')

    def test_waitlist_rejected(self):
        with self.assertRaises(PreviewBridgeError):
            rail_leg_to_preview(rail('WL 12'))

    def test_stale_fare_rejected(self):
        with self.assertRaises(PreviewBridgeError):
            rail_leg_to_preview(rail(fare_cached=True))

    def test_stale_availability_rejected(self):
        with self.assertRaises(PreviewBridgeError):
            rail_leg_to_preview(rail(availability_cached=True))

    def test_comparison_incomplete(self):
        batch=rail_comparison_to_previews(RailComparison((rail(),),(),True,4),observed_at=OBS)
        self.assertTrue(batch.incomplete)
        self.assertEqual(len(batch.previews),1)

    def test_comparison_rejection(self):
        batch=rail_comparison_to_previews(RailComparison((rail('WL 1'),),(),False,4))
        self.assertEqual(batch.previews,())
        self.assertTrue(batch.incomplete)

    def test_bus_quote(self):
        p=bus_seat_quote_to_preview(bus(),origin_city='Delhi',destination_city='Jaipur',observed_at=OBS)
        self.assertEqual(p.mode,Mode.BUS)
        self.assertEqual(p.fare_paise,59745)
        self.assertEqual(p.availability_status,'UNCONFIRMED')
        self.assertEqual(p.origin_stop,'Delhi::Gate 1')

    def test_bus_no_bookability(self):
        p=bus_seat_quote_to_preview(bus(),origin_city='Delhi',destination_city='Jaipur')
        self.assertFalse(p.verified)
        self.assertFalse(p.booking_guaranteed)

    def test_bus_requires_cities(self):
        with self.assertRaises(PreviewBridgeError):
            bus_seat_quote_to_preview(bus(),origin_city='Delhi',destination_city='Delhi')

    def test_bad_observation(self):
        with self.assertRaises(PreviewBridgeError):
            rail_leg_to_preview(rail(),observed_at=T)

    def test_bus_not_search_inventory(self):
        with self.assertRaises(PreviewBridgeError):
            bus_seat_quote_to_preview({'text':'untrusted'},origin_city='Delhi',destination_city='Jaipur')

if __name__=='__main__':
    unittest.main()
