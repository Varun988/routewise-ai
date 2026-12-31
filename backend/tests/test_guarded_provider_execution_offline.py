"""Offline guard/coordinator contracts. No external API calls."""
from datetime import date, datetime, timedelta, timezone
import pytest
from routewise.provider_guard import ProviderGuard, GuardPolicy, GuardError
from routewise.provider_query_planner import ProviderQuery, plan_provider_queries
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.location_pipeline_bridge import resolve_query_plan
from routewise.multimodal_provider_coordinator import execute_multimodal_plan
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from test_city_preference_integration import REG

DAY = date(2027,1,5)
IST = timezone(timedelta(hours=5,minutes=30))
T = datetime(2027,1,5,8,tzinfo=IST)

def preview(mode, a, b):
    return OptionPreview(mode,'OFFLINE','FAKE',a,b,T,T+timedelta(hours=2),100000,T,
                         availability_status='AVAILABLE',data_mode='SYNTHETIC_TEST')

def test_real_guard_caches_and_enforces_rate_limit():
    guard = ProviderGuard({'rail':GuardPolicy(max_calls_per_window=1,
        max_calls_per_session=2)},enabled=True,clock=lambda:100.0)
    q = ProviderQuery('TRAIN','SBC','NDLS',DAY,False)
    count = []
    def execute(query):
        count.append(query)
        return (preview(Mode.TRAIN,'SBC','NDLS'),)
    first=guard.run('rail',q,execute)
    second=guard.run('rail',q,execute)
    assert not first.from_cache and second.from_cache
    assert len(count)==1
    different=ProviderQuery('TRAIN','MMCT','NDLS',DAY,False)
    with pytest.raises(GuardError,match='Rate limit'):
        guard.run('rail',different,execute)

def test_real_coordinator_receives_terminal_codes_and_deduplicates():
    edges=[NetworkEdge('Bengaluru','Delhi','TRAIN',320000,2400)]
    graph=discover_paths(edges,'Bengaluru','Delhi')
    source=plan_provider_queries(graph.paths,DAY)
    resolved=resolve_query_plan(source,REG)
    guard=ProviderGuard({'rail':GuardPolicy(max_calls_per_window=3)},enabled=True)
    received=[]
    def rail_search(*,origin,destination,journey_date):
        received.append((origin,destination,journey_date))
        return (preview(Mode.TRAIN,origin,destination),)
    result=execute_multimodal_plan(resolved.plan,guard,rail_search=rail_search,
                                    max_executions=3)
    assert received==[('SBC','NDLS',DAY)]
    assert len(result.inventory)==1
    assert not result.failed and not result.skipped
    assert result.outcomes[0].status=='OK'

def test_missing_adapter_reports_unavailable():
    edges=[NetworkEdge('Bengaluru','Delhi','TRAIN',320000,2400)]
    source=plan_provider_queries(discover_paths(edges,'Bengaluru','Delhi').paths,DAY)
    resolved=resolve_query_plan(source,REG)
    guard=ProviderGuard({'rail':GuardPolicy()},enabled=True)
    result=execute_multimodal_plan(resolved.plan,guard,max_executions=3)
    assert result.skipped
    assert any(o.status=='PROVIDER_UNAVAILABLE' for o in result.outcomes)
