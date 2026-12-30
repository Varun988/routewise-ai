import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from routewise.providers.models import RailQuery
from routewise.providers.mock_rail import MockRailProvider
from routewise.providers.cost_control import CreditLedger
from routewise.providers.request_planner import Lookup,RequestPlanner,plan_unique_routes
from routewise.providers.budget import BudgetExceeded

Q=RailQuery('12345','NDLS','BCT','2027-01-05','3A')
Q2=RailQuery('12346','NDLS','BCT','2027-01-05','3A')

def make(max_calls=10,credits=20):
    provider=MockRailProvider({Q:{'status':'CNF','fare_inr':500},Q2:{'status':'CNF','fare_inr':700}})
    ledger=CreditLedger(max_calls,credits,100,200)
    return provider,ledger,RequestPlanner({'train':provider},ledger,ttl_seconds=30)

class ProviderCostsV072Tests(unittest.TestCase):
    def test_shared_legs_deduplicated(self):
        routes=[{'legs':[{'kind':'INTERCITY','mode':'train','service_id':'S1'}]},
                {'legs':[{'kind':'INTERCITY','mode':'train','service_id':'S1'},
                         {'kind':'INTERCITY','mode':'train','service_id':'S2'}]}]
        items=plan_unique_routes(routes,{('train','S1'):Q,('train','S2'):Q2})
        self.assertEqual(len(items),2)
        provider,ledger,planner=make()
        result=planner.execute('s',items)
        self.assertEqual(result.executed,2)
        self.assertEqual(provider.calls,2)

    def test_cache_reuse(self):
        p,l,c=make();t=datetime(2027,1,1,tzinfo=timezone.utc)
        c.execute('s',[Lookup('train',Q)],now=t)
        r=c.execute('another',[Lookup('train',Q)],now=t+timedelta(seconds=10))
        self.assertEqual(r.cache_hits,1)
        self.assertEqual(p.calls,1)

    def test_budget_exhaustion(self):
        p,l,c=make(max_calls=1)
        r=c.execute('s',[Lookup('train',Q),Lookup('train',Q2)])
        self.assertTrue(r.incomplete)
        self.assertEqual(r.executed,1)
        self.assertEqual(p.calls,1)

    def test_weighted_credits(self):
        p,l,c=make(credits=2)
        r=c.execute('s',[Lookup('train',Q,2),Lookup('train',Q2,2)])
        self.assertEqual(r.executed,1)
        self.assertEqual(l.snapshot('s')[0].credits,2)

    def test_failure_counts(self):
        p,l,c=make(max_calls=1)
        bad=RailQuery('99999','NDLS','BCT','2027-01-05','3A')
        r=c.execute('s',[Lookup('train',bad),Lookup('train',Q)])
        self.assertTrue(r.incomplete)
        self.assertEqual(r.executed,1)
        self.assertEqual(l.snapshot('s')[0].calls,1)

    def test_concurrent_limits(self):
        ledger=CreditLedger(max_calls_per_search=100,max_credits_per_search=100,
                            max_calls_total=5,max_credits_total=5)
        def reserve(_):
            try:ledger.reserve('s');return True
            except BudgetExceeded:return False
        with ThreadPoolExecutor(max_workers=10) as pool:
            outcomes=list(pool.map(reserve,range(40)))
        self.assertEqual(sum(outcomes),5)

    def test_concurrent_same_query(self):
        p,l,c=make()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:c.execute('s',[Lookup('train',Q)]),range(8)))
        self.assertEqual(p.calls,1)
        self.assertEqual(sum(x.executed for x in results),1)

    def test_unknown_provider_not_called(self):
        p,l,c=make()
        r=c.execute('s',[Lookup('flight',Q)])
        self.assertTrue(r.incomplete)
        self.assertEqual(l.snapshot('s')[0].calls,0)

if __name__=='__main__':unittest.main()
