import unittest
from datetime import date, datetime, timezone
from routewise.providers.models import RailQuery, Availability
from routewise.providers.base import ProviderError
from routewise.providers.irctc_dev_contract import (
    search_spec,schedule_spec,fare_spec,availability_spec,normalize_quote)

Q=RailQuery('22691','SBC','NZM','2027-01-05','3A','GN')

class IrctcDevContractTests(unittest.TestCase):
    def test_search_date(self):
        spec=search_spec('SBC','NZM',date(2027,1,5))
        self.assertEqual(spec.params['date'],'2027-01-05')

    def test_availability_date(self):
        spec=availability_spec(Q)
        self.assertEqual(spec.params['date'],'05-01-2027')
        self.assertEqual(spec.params['quota'],'GN')

    def test_fare_parameters(self):
        spec=fare_spec(Q)
        self.assertEqual(spec.params['class'],'3A')
        self.assertEqual(spec.path,'/api/v1/trains/22691/fare')

    def test_schedule_and_invalid_number(self):
        self.assertEqual(schedule_spec('22691').path,'/api/v1/trains/22691')
        with self.assertRaises(ValueError):schedule_spec('MOCK-22691')

    def test_confirmed_offline_contract(self):
        q=normalize_quote(Q,fare_payload={'fare_inr':1250},
                          availability_payload={'status':'CNF'},
                          fetched_at=datetime(2027,1,1,tzinfo=timezone.utc))
        self.assertTrue(q.eligible())
        self.assertEqual(q.source_mode,'MOCK')

    def test_waitlist_not_eligible(self):
        q=normalize_quote(Q,fare_payload={'fare_inr':1250},
                          availability_payload={'status':'GNWL/6'})
        self.assertEqual(q.availability,Availability.WAITLIST)
        self.assertFalse(q.eligible(allow_rac=True))

    def test_missing_fields_fail_closed(self):
        with self.assertRaises(ProviderError):
            normalize_quote(Q,fare_payload={'fare':1250},availability_payload={'status':'CNF'})
        with self.assertRaises(ProviderError):
            normalize_quote(Q,fare_payload={'fare_inr':1250},availability_payload={'seat':'CNF'})

if __name__=='__main__':unittest.main()
