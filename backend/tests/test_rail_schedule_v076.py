import copy
import unittest
from routewise.providers.rail_schedule import normalize_schedule,ScheduleDataError


def sample():
    return {'success':True,'cached':True,'data':{
        'trainNo':'26502','trainName':'VANDE BHARAT EXP',
        'originCode':'GKP','destinationCode':'PPTA',
        'runningDays':['Mon','Tue'], 'totalDistance':384,
        'stationCodes':['GKP','NKE','PPTA'],
        'stations':[
            {'seq':1,'code':'GKP','name':'GORAKHPUR JN','arrival':None,'arrivalMin':None,'arrivalDayOffset':None,'departure':'05:40','departureMin':340,'dayOffset':0,'distanceKm':0},
            {'seq':2,'code':'NKE','name':'NARKATIAGANJ JN','arrival':'08:08','arrivalMin':488,'arrivalDayOffset':0,'departure':'08:10','departureMin':490,'dayOffset':0,'distanceKm':151},
            {'seq':3,'code':'PPTA','name':'PATLIPUTRA','arrival':'12:45','arrivalMin':765,'arrivalDayOffset':0,'departure':None,'departureMin':None,'dayOffset':0,'distanceKm':384},
        ]}}

class ScheduleTests(unittest.TestCase):
    def test_valid(self):
        schedule=normalize_schedule(sample())
        self.assertEqual(schedule.train_number,'26502')
        self.assertEqual(schedule.stops[1].departure_minute,490)
        self.assertTrue(schedule.cached)

    def test_overnight(self):
        data=sample()
        stop=data['data']['stations'][2]
        stop.update(arrival='00:45',arrivalMin=45,arrivalDayOffset=1)
        schedule=normalize_schedule(data)
        self.assertEqual(schedule.stops[-1].arrival_minute,1485)

    def test_clock_mismatch(self):
        data=sample();data['data']['stations'][1]['arrivalMin']=489
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)

    def test_out_of_order(self):
        data=sample();data['data']['stations'][1]['arrivalMin']=240;data['data']['stations'][1]['arrival']='04:00'
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)

    def test_endpoint_mismatch(self):
        data=sample();data['data']['originCode']='NDLS'
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)

    def test_failed_response(self):
        data=sample();data['success']=False
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)

    def test_missing_station(self):
        data=sample();del data['data']['stations'][1]['departure']
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)

    def test_station_code_mismatch(self):
        data=sample();data['data']['stationCodes'][1]='ABC'
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)

    def test_invalid_days(self):
        data=sample();data['data']['runningDays']=['Mon','Mon']
        with self.assertRaises(ScheduleDataError):normalize_schedule(data)
