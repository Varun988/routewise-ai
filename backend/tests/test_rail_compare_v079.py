import unittest
from routewise.providers.rail_compare import compare_rail
from routewise.providers.rail_http import RailOperationProvider
from routewise.providers.request_planner import RequestPlanner
from routewise.providers.cost_control import CreditLedger

class FakeRail:
    def __init__(self,status='AVAILABLE-0042',kind='AVAILABLE',cached=False):
        self.calls=[];self.status=status;self.kind=kind;self.cached=cached
    def search(self,origin,destination,day):
        self.calls.append('search')
        return {'success':True,'data':[{'trainNo':'12557','fromStation':origin,'toStation':destination}]}
    def schedule(self,number):
        self.calls.append('schedule')
        return {'success':True,'data':{'trainNo':number,'trainName':'TEST EXP','originCode':'NKE','destinationCode':'ANVT','runningDays':['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],'totalDistance':100,'stationCodes':['NKE','ANVT'],'stations':[{'seq':1,'code':'NKE','name':'NKE','arrival':None,'arrivalMin':None,'arrivalDayOffset':None,'departure':'23:00','departureMin':1380,'dayOffset':0,'distanceKm':0},{'seq':2,'code':'ANVT','name':'ANVT','arrival':'05:00','arrivalMin':300,'arrivalDayOffset':1,'departure':None,'departureMin':None,'dayOffset':1,'distanceKm':100}]}}
    def fare(self,number,origin,destination,cls,quota):
        self.calls.append('fare')
        return {'success':True,'trainNumber':number,'from':origin,'to':destination,'quota':quota,'fares':[{'class':cls,'totalFare':1300}],'_cached':False}
    def availability(self,number,origin,destination,day,cls,quota):
        self.calls.append('availability')
        return {'success':True,'trainNumber':number,'from':origin,'to':destination,'class':cls,'quota':quota,'date':'21-11-2026','_cached':self.cached,'availability':[{'date':'2026-11-21','status':self.status,'type':self.kind}]}

def setup(fake,limit=10):
    ledger=CreditLedger(max_calls_per_search=limit,max_credits_per_search=limit,max_calls_total=limit,max_credits_total=limit)
    return RequestPlanner({'train':RailOperationProvider(fake)},ledger,ttl_seconds=0)

def run(fake,limit=10):
    return compare_rail(setup(fake,limit),'s',origin='NKE',destination='ANVT',travel_date='2026-11-21')

class CompareTests(unittest.TestCase):
    def test_valid(self):
        fake=FakeRail();result=run(fake)
        self.assertEqual(len(result.journeys),1)
        self.assertEqual(result.journeys[0].fare_inr,1300)
        self.assertEqual(result.executed,4)
        self.assertFalse(result.live_verified)
    def test_waitlist(self):
        result=run(FakeRail('GNWL271/WL140','WAITLIST'))
        self.assertFalse(result.journeys)
        self.assertEqual(result.rejected[0][1],'validation failed')
    def test_cached(self):
        result=run(FakeRail(cached=True))
        self.assertFalse(result.journeys)
    def test_budget_exhausted(self):
        result=run(FakeRail(),limit=2)
        self.assertTrue(result.incomplete)
        self.assertFalse(result.journeys)
        self.assertEqual(result.executed,2)
    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            compare_rail(setup(FakeRail()),'s',origin='NKE',destination='ANVT',travel_date='2026-11-21',max_candidates=0)
