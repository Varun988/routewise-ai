import json
import unittest
from datetime import datetime, timezone
from routewise.providers.rail_http import RailHttpClient, RailOperation, RailOperationProvider, RailTransportError
from routewise.providers.request_planner import RequestPlanner
from routewise.providers.cost_control import CreditLedger
from routewise.providers.rail_cancellation_lookup import lookup_cancellation

NOW = datetime(2026, 10, 23, 12, 25, tzinfo=timezone.utc)
def fixture():
    return {'success':True, 'dateISO':'2026-10-23', 'syncedAt':'2026-10-23T12:23:57Z',
            'isArchivedFallback':False, 'total':1, 'fullyCancelledCount':1, 'partiallyCancelledCount':0,
            'trains':[{'trainNumber':'11002', 'startDate':'23-10-2026',
                       'cancellationType':'FULLY_CANCELLED', 'isPartial':False}]}
class FakeProvider:
    def __init__(self, data): self.data=data; self.calls=0
    def quote(self, operation):
        self.calls += 1
        assert operation == RailOperation('cancellation', ())
        return self.data
def setup(data, limit=2):
    provider=FakeProvider(data)
    ledger=CreditLedger(max_calls_per_search=limit, max_credits_per_search=limit,
                        max_calls_total=limit, max_credits_total=limit)
    planner=RequestPlanner({'train':provider}, ledger, ttl_seconds=60)
    args=dict(train_number='11002', service_date='2026-10-23', boarding='AAA',
              destination='BBB', station_codes=('AAA','BBB'), now=NOW)
    return provider,planner,args
class CancellationLookupTests(unittest.TestCase):
    def test_full_cancellation(self):
        p,planner,args=setup(fixture())
        result=lookup_cancellation(planner,'s',**args)
        self.assertEqual(result.decision.reason,'fully cancelled')
        self.assertEqual(p.calls,1)
    def test_cache(self):
        p,planner,args=setup(fixture())
        lookup_cancellation(planner,'s',**args)
        result=lookup_cancellation(planner,'s',**args)
        self.assertEqual(p.calls,1)
        self.assertEqual(result.cache_hits,1)
    def test_incomplete(self):
        data=fixture();data['total']=2
        p,planner,args=setup(data)
        self.assertEqual(lookup_cancellation(planner,'s',**args).decision.reason,'incomplete cancellation list')
    def test_archived(self):
        data=fixture();data['isArchivedFallback']=True
        p,planner,args=setup(data)
        self.assertFalse(lookup_cancellation(planner,'s',**args).decision.permitted)
    def test_budget(self):
        p,planner,args=setup(fixture(),limit=0)
        self.assertFalse(lookup_cancellation(planner,'s',**args).decision.permitted)
        self.assertEqual(p.calls,0)
    def test_wrong_date(self):
        data=fixture();data['dateISO']='2026-10-22'
        p,planner,args=setup(data)
        self.assertEqual(lookup_cancellation(planner,'s',**args).decision.reason,'wrong snapshot date')
    def test_http_path(self):
        urls=[]
        class Response:
            status=200
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def read(self,n):return json.dumps(fixture()).encode()
        def opener(req,timeout):urls.append(req.full_url);return Response()
        client=RailHttpClient(enabled=True,api_key='dummy',opener=opener)
        self.assertEqual(RailOperationProvider(client).quote(RailOperation('cancellation',()))['total'],1)
        self.assertEqual(urls,['https://api.irctc.dev/api/v1/trains/cancelled'])
    def test_disabled(self):
        with self.assertRaises(RailTransportError):
            RailHttpClient(enabled=False,api_key='dummy').cancellation()
