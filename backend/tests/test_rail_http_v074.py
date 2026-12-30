import json,unittest
from urllib.parse import urlsplit,parse_qs
from routewise.providers.base import ProviderError
from routewise.providers.rail_http import RailHttpClient,RailOperation,RailOperationProvider
from routewise.providers.request_planner import RequestPlanner,Lookup
from routewise.providers.cost_control import CreditLedger
class Response:
    status=200
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,n):return json.dumps({'success':True,'data':[]}).encode()
class RailHttpV074Tests(unittest.TestCase):
    def test_disabled(self):
        with self.assertRaises(ProviderError):RailHttpClient(opener=lambda *a,**k:None).schedule('22691')
    def test_missing_key(self):
        with self.assertRaises(ProviderError):RailHttpClient(enabled=True,api_key='',opener=lambda *a,**k:None).schedule('22691')
    def test_dates(self):
        seen=[]
        def fake(req,timeout):seen.append(req);return Response()
        c=RailHttpClient(enabled=True,api_key='secret',opener=fake)
        c.search('NDLS','BCT','2027-01-05');c.availability('22691','NDLS','BCT','2027-01-05','3A')
        self.assertEqual(parse_qs(urlsplit(seen[0].full_url).query)['date'],['2027-01-05'])
        self.assertEqual(parse_qs(urlsplit(seen[1].full_url).query)['date'],['05-01-2027'])
        self.assertEqual(seen[0].get_header('X-api-key'),'secret')
    def test_invalid_inputs(self):
        c=RailHttpClient(enabled=True,api_key='secret',opener=lambda *a,**k:None)
        with self.assertRaises(ValueError):c.search('../NDLS','BCT','2027-01-05')
        with self.assertRaises(ValueError):c.schedule('MOCK-1')
    def test_planner_budget(self):
        calls=[]
        def fake(req,timeout):calls.append(1);return Response()
        provider=RailOperationProvider(RailHttpClient(enabled=True,api_key='secret',opener=fake))
        ledger=CreditLedger(max_calls_per_search=1,max_credits_per_search=1,max_calls_total=1,max_credits_total=1)
        result=RequestPlanner({'train':provider},ledger).execute('s',[
            Lookup('train',RailOperation('schedule',('22691',))),
            Lookup('train',RailOperation('schedule',('22692',)))])
        self.assertEqual(result.executed,1);self.assertTrue(result.incomplete);self.assertEqual(len(calls),1)
