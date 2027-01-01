"""Offline guard regression; never invokes an external provider."""
from datetime import date
from routewise.multimodal_provider_coordinator import execute_multimodal_plan
from routewise.provider_query_planner import ProviderQuery, QueryPlan
from routewise.provider_guard import ProviderGuard, GuardPolicy


def test_unconfigured_flight_is_unavailable_without_guard_execution():
    query=ProviderQuery('FLIGHT','bengaluru','delhi',date(2027,1,20),False)
    plan=QueryPlan((query,),(),0,False,1)
    guard=ProviderGuard({'kiwi':GuardPolicy()},enabled=False)
    result=execute_multimodal_plan(plan,guard,flight_search=None,allow_live_flights=False)
    assert result.attempted == 0
    assert result.failed == 0
    assert result.skipped == 1
    assert result.outcomes[0].status == 'PROVIDER_UNAVAILABLE'
    assert result.inventory == ()


def test_injected_flight_adapter_uses_existing_guard_offline():
    query=ProviderQuery('FLIGHT','bengaluru','delhi',date(2027,1,20),False)
    plan=QueryPlan((query,),(),0,False,1)
    guard=ProviderGuard({'kiwi':GuardPolicy()},enabled=True)
    calls=[]
    def injected(*,origin,destination,journey_date):
        calls.append((origin,destination,journey_date))
        return ()
    result=execute_multimodal_plan(plan,guard,flight_search=injected,allow_live_flights=False)
    assert result.attempted == 1 and result.failed == 0
    assert result.outcomes[0].status == 'OK'
    assert calls == [('BLR','DEL',date(2027,1,20))]
