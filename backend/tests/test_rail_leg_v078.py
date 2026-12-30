import unittest
from datetime import date
from routewise.providers.rail_schedule import normalize_schedule
from routewise.providers.rail_ticket import normalize_fare,normalize_availability
from routewise.providers.rail_leg import compose_rail_leg,RailLegError


def data():
    schedule=normalize_schedule({'success':True,'data':{
        'trainNo':'12557','trainName':'TEST EXP','originCode':'NKE','destinationCode':'ANVT',
        'runningDays':['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],'totalDistance':100,
        'stationCodes':['NKE','ANVT'],'stations':[
            {'seq':1,'code':'NKE','name':'NKE','arrival':None,'arrivalMin':None,'arrivalDayOffset':None,'departure':'23:00','departureMin':1380,'dayOffset':0,'distanceKm':0},
            {'seq':2,'code':'ANVT','name':'ANVT','arrival':'05:00','arrivalMin':300,'arrivalDayOffset':1,'departure':None,'departureMin':None,'dayOffset':1,'distanceKm':100}]}})
    fare=normalize_fare({'success':True,'trainNumber':'12557','from':'NKE','to':'ANVT','quota':'GN','fares':[{'class':'3A','totalFare':1300}],'_cached':False},train='12557',origin='NKE',destination='ANVT',travel_class='3A')
    availability=normalize_availability({'success':True,'trainNumber':'12557','from':'NKE','to':'ANVT','quota':'GN','class':'3A','date':'21-11-2026','_cached':False,'availability':[{'date':'2026-11-21','status':'AVAILABLE-0042','type':'AVAILABLE'}]},train='12557',origin='NKE',destination='ANVT',travel_class='3A',travel_date='2026-11-21')
    return schedule,fare,availability

class RailLegTests(unittest.TestCase):
    def test_valid_overnight(self):
        leg=compose_rail_leg(*data())
        self.assertEqual(leg.depart.isoformat(),'2026-11-21T23:00:00')
        self.assertEqual(leg.arrive.isoformat(),'2026-11-22T05:00:00')
        self.assertEqual(leg.fare_inr,1300)
        self.assertFalse(leg.live_verified)
    def test_wrong_train(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(s,replace(f,train_number='99999'),a)
    def test_reversed_segment(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(s,replace(f,origin='ANVT',destination='NKE'),replace(a,origin='ANVT',destination='NKE'))
    def test_waitlist_rejected(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(s,f,replace(a,eligible=False,status='GNWL50',category='WAITLIST'))
    def test_cached_availability_rejected(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(s,f,replace(a,cached=True))
    def test_cached_fare_rejected(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(s,replace(f,cached=True),a)
    def test_rac_default_rejected(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(s,f,replace(a,category='RAC',status='RAC 12'))
    def test_rac_opt_in(self):
        s,f,a=data()
        from dataclasses import replace
        leg=compose_rail_leg(s,f,replace(a,category='RAC',status='RAC 12'),allow_rac=True)
        self.assertEqual(leg.status,'RAC 12')
    def test_not_running_day(self):
        s,f,a=data()
        from dataclasses import replace
        with self.assertRaises(RailLegError):compose_rail_leg(replace(s,running_days=('Mon',)),f,a)
