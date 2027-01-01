import unittest
from datetime import date,datetime,timedelta,timezone
from routewise.provider_query_planner import ProviderQuery,QueryPlan
from routewise.provider_guard import ProviderGuard,GuardPolicy
from routewise.multimodal_provider_coordinator import execute_multimodal_plan
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.inventory_route_integration import build_routes_from_inventory

T=datetime(2027,1,5,6,tzinfo=timezone(timedelta(hours=5,minutes=30)))
D=date(2027,1,5)
def preview(mode,a,b,dep,arr,fare):
    return OptionPreview(mode,'MOCK','REF',a,b,T+timedelta(hours=dep),
                         T+timedelta(hours=arr),fare,T-timedelta(days=1),
                         availability_status='AVAILABLE')

class MultiTests(unittest.TestCase):
    def setUp(self):
        p=GuardPolicy(max_calls_per_window=20,max_calls_per_session=20)
        self.guard=ProviderGuard({'kiwi':p,'bus':p,'rail':p},enabled=True)
        self.bus=ProviderQuery('BUS','A','B',D,False)
        self.rail=ProviderQuery('TRAIN','B','D',D,True)
        self.flight=ProviderQuery('FLIGHT','Bangalore','Delhi',D,False)

    def plan(self,*q):
        return QueryPlan(tuple(q),(),0,False,20)

    def test_bus_train_inventory(self):
        report=execute_multimodal_plan(self.plan(self.bus,self.rail),self.guard,
            bus_search=lambda **k:[preview(Mode.BUS,'A','B',0,2,70000)],
            rail_search=lambda **k:[preview(Mode.TRAIN,'B','D',5,11,100000)])
        self.assertEqual(len(report.inventory),2)
        result=build_routes_from_inventory(report,origin_stop='A',destination_stop='D')
        self.assertEqual(result.routes[0].total_fare_paise,170000)

    def test_missing_bus_adapter(self):
        r=execute_multimodal_plan(self.plan(self.bus),self.guard)
        self.assertEqual(r.outcomes[0].status,'PROVIDER_UNAVAILABLE')

    def test_missing_rail_adapter(self):
        r=execute_multimodal_plan(self.plan(self.rail),self.guard)
        self.assertEqual(r.skipped,1)

    def test_wrong_mode_rejected(self):
        r=execute_multimodal_plan(self.plan(self.bus),self.guard,
            bus_search=lambda **k:[preview(Mode.TRAIN,'A','B',0,2,70000)])
        self.assertEqual(r.failed,1)
        self.assertEqual(r.inventory,())

    def test_unstructured_rejected(self):
        r=execute_multimodal_plan(self.plan(self.bus),self.guard,bus_search=lambda **k:['raw'])
        self.assertEqual(r.failed,1)

    def test_provider_budget(self):
        r=execute_multimodal_plan(self.plan(self.bus,self.rail),self.guard,
            bus_search=lambda **k:[],rail_search=lambda **k:[],max_executions=1)
        self.assertEqual(r.attempted,1)
        self.assertTrue(r.truncated)

    def test_dedup(self):
        r=execute_multimodal_plan(self.plan(self.bus,self.bus),self.guard,bus_search=lambda **k:[])
        self.assertEqual(r.attempted,1)
        self.assertEqual(r.skipped,1)

    def test_guard_cache(self):
        calls=[]
        def fake(**k):
            calls.append(k)
            return []
        execute_multimodal_plan(self.plan(self.bus),self.guard,bus_search=fake)
        r=execute_multimodal_plan(self.plan(self.bus),self.guard,bus_search=fake)
        self.assertTrue(r.outcomes[0].from_cache)
        self.assertEqual(len(calls),1)

    def test_flight_injected(self):
        r=execute_multimodal_plan(self.plan(self.flight),self.guard,
            flight_search=lambda **k:[preview(Mode.FLIGHT,'Bangalore','Delhi',0,3,200000)])
        self.assertEqual(r.outcomes[0].status,'OK')

    def test_live_disabled(self):
        r=execute_multimodal_plan(self.plan(self.flight),self.guard)
        self.assertEqual(r.failed,0)
        self.assertEqual(r.attempted,0)
        self.assertEqual(r.skipped,1)
        self.assertEqual(r.outcomes[0].status,'PROVIDER_UNAVAILABLE')

    def test_invalid_limit(self):
        with self.assertRaises(ValueError):
            execute_multimodal_plan(self.plan(self.bus),self.guard,max_executions=0)


if __name__=='__main__':
    unittest.main()
