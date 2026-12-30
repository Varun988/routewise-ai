import unittest
from datetime import datetime,timedelta,timezone
from routewise.multimodal import Mode
from routewise.option_previews import OptionPreview
from routewise.transfer_feasibility import LocalTransfer
from routewise.journey_preferences import TravelPreferences,PreferenceError,search_previews

IST=timezone(timedelta(hours=5,minutes=30))
T=datetime(2027,1,5,10,tzinfo=IST)
def leg(mode, service, origin, destination, depart, arrive, fare, status='UNCONFIRMED'):
    return OptionPreview(mode,'TEST',service,origin,destination,depart,arrive,fare,T-timedelta(days=1),availability_status=status)

class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.bus=leg(Mode.BUS,'bus','A','D',T,T+timedelta(hours=20),150000)
        self.flight=leg(Mode.FLIGHT,'flight','A','D',T,T+timedelta(hours=2),500000)
        self.train=leg(Mode.TRAIN,'train','A','D',T,T+timedelta(hours=15),180000,'CONFIRMED')
        self.ab=leg(Mode.BUS,'ab','A','B',T,T+timedelta(hours=3),50000)
        self.bd=leg(Mode.TRAIN,'bd','B','D',T+timedelta(hours=5),T+timedelta(hours=12),70000,'CONFIRMED')
        self.options=[self.bus,self.flight,self.train,self.ab,self.bd]
    def search(self,prefs):
        return search_previews(self.options,origin_stop='A',destination_stop='D',preferences=prefs)
    def test_cheapest_multimodal(self):
        self.assertEqual(self.search(TravelPreferences())[0].modes,('BUS','TRAIN'))
    def test_fastest_direct(self):
        self.assertEqual(self.search(TravelPreferences(priority='FASTEST'))[0].modes,('FLIGHT',))
    def test_budget(self):
        r=self.search(TravelPreferences(max_fare_paise=130000))
        self.assertEqual(len(r),1)
        self.assertEqual(r[0].total_fare_paise,120000)
    def test_duration_limit(self):
        r=self.search(TravelPreferences(max_duration_minutes=3*60))
        self.assertEqual([x.modes for x in r],[('FLIGHT',)])
    def test_no_transfers(self):
        self.assertTrue(all(len(x.legs)==1 for x in self.search(TravelPreferences(max_transfers=0))))
    def test_exclude_flight(self):
        r=self.search(TravelPreferences(allowed_modes=frozenset((Mode.TRAIN,Mode.BUS))))
        self.assertTrue(all(Mode.FLIGHT not in [leg.mode for leg in x.legs] for x in r))
    def test_waitlist_excluded(self):
        wl=leg(Mode.TRAIN,'wl','A','D',T,T+timedelta(hours=5),100,'WAITLIST')
        r=search_previews([wl],origin_stop='A',destination_stop='D')
        self.assertEqual(r,[])
    def test_rac_policy(self):
        rac=leg(Mode.TRAIN,'rac','A','D',T,T+timedelta(hours=5),100,'RAC')
        self.assertEqual(search_previews([rac],origin_stop='A',destination_stop='D'),[])
        self.assertEqual(len(search_previews([rac],origin_stop='A',destination_stop='D',preferences=TravelPreferences(allow_rac=True))),1)
    def test_unknown_policy(self):
        r=self.search(TravelPreferences(allow_unknown_availability=False))
        self.assertEqual([x.modes for x in r],[('TRAIN',)])
    def test_arrival_deadline(self):
        r=self.search(TravelPreferences(arrive_by=T+timedelta(hours=3)))
        self.assertEqual([x.modes for x in r],[('FLIGHT',)])
    def test_invalid_budget(self):
        with self.assertRaises(PreferenceError): TravelPreferences(max_fare_paise=-1)
    def test_naive_deadline(self):
        with self.assertRaises(PreferenceError): TravelPreferences(arrive_by=datetime(2027,1,5))
    def test_all_remain_unverified(self):
        self.assertTrue(all(not r.verified_itinerary for r in self.search(TravelPreferences())))

if __name__=='__main__': unittest.main()
