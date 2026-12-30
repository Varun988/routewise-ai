import unittest
from routewise.providers.rail_ticket import normalize_fare,normalize_availability,TicketDataError


def fare():
    return {'success':True,'trainNumber':'12558','from':'ANVT','to':'NKE','quota':'GN',
            'fares':[{'class':'SL','totalFare':505},{'class':'3A','totalFare':1300}], '_cached':False}


def availability(status='AVAILABLE-0042',kind='AVAILABLE'):
    return {'success':True,'trainNumber':'12557','from':'NKE','to':'ANVT','quota':'GN',
            'class':'3A','date':'21-11-2026','_cached':False,
            'availability':[{'date':'2026-11-20','status':'GNWL160/WL110','type':'WAITLIST'},
                            {'date':'2026-11-21','status':status,'type':kind}]}


def nf(payload=None,**kwargs):
    return normalize_fare(payload if payload is not None else fare(),train='12558',origin='ANVT',destination='NKE',travel_class='SL',**kwargs)


def na(payload=None,**kwargs):
    return normalize_availability(payload if payload is not None else availability(),train='12557',origin='NKE',destination='ANVT',travel_date='2026-11-21',travel_class='3A',**kwargs)

class TicketTests(unittest.TestCase):
    def test_fare(self):self.assertEqual(nf().amount_inr,505)
    def test_fare_other_class(self):
        self.assertEqual(normalize_fare(fare(),train='12558',origin='ANVT',destination='NKE',travel_class='3A').amount_inr,1300)
    def test_missing_class(self):
        with self.assertRaises(TicketDataError):normalize_fare(fare(),train='12558',origin='ANVT',destination='NKE',travel_class='2A')
    def test_invalid_fare(self):
        data=fare();data['fares'][0]['totalFare']=True
        with self.assertRaises(TicketDataError):nf(data)
    def test_wrong_train(self):
        data=fare();data['trainNumber']='99999'
        with self.assertRaises(TicketDataError):nf(data)
    def test_available(self):self.assertTrue(na().eligible)
    def test_cached_not_bookable(self):
        data=availability();data['_cached']=True
        result=na(data)
        self.assertTrue(result.cached)
        self.assertFalse(result.eligible)
    def test_waitlist(self):self.assertFalse(na(availability('GNWL271/WL140','WAITLIST')).eligible)
    def test_regret(self):self.assertFalse(na(availability('REGRET/GNWL151','REGRET')).eligible)
    def test_unknown(self):self.assertFalse(na(availability('MYSTERY','OTHER')).eligible)
    def test_inconsistent_available(self):self.assertFalse(na(availability('GNWL271/WL140','AVAILABLE')).eligible)
    def test_rac_default_excluded(self):self.assertFalse(na(availability('RAC 12','RAC')).eligible)
    def test_rac_opt_in(self):self.assertTrue(na(availability('RAC 12','RAC'),allow_rac=True).eligible)
    def test_wrong_date(self):
        data=availability();data['date']='20-11-2026'
        with self.assertRaises(TicketDataError):na(data)
    def test_missing_exact_date(self):
        data=availability();data['availability']=data['availability'][:1]
        with self.assertRaises(TicketDataError):na(data)
    def test_duplicate_exact_date(self):
        data=availability();data['availability'].append(dict(data['availability'][-1]))
        with self.assertRaises(TicketDataError):na(data)
    def test_wrong_class(self):
        data=availability();data['class']='SL'
        with self.assertRaises(TicketDataError):na(data)
