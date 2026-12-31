"""Offline reviewed-terminal integration contracts; all inventory is synthetic."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import pytest
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.provider_query_planner import plan_provider_queries
from routewise.location_registry import Stop, LocationRegistry, LocationResolutionError
from routewise.location_pipeline_bridge import resolve_query_plan, canonicalize_previews
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.city_level_recommendations import build_city_candidates
from test_three_mode_itineraries_v0118 import inventory, registry as fixture_registry, run, modes

DAY=date(2027,1,5)
IST=timezone(timedelta(hours=5,minutes=30))


def reviewed_registry():
    return LocationRegistry('v0172-offline', (
        Stop('rail:SBC','Bengaluru','TRAIN','SBC','Bangalore City'),
        Stop('rail:YPR','Bengaluru','TRAIN','YPR','Yesvantpur'),
        Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi'),
        Stop('air:BLR','Bengaluru','FLIGHT','BLR','Kempegowda'),
        Stop('air:DEL','Delhi','FLIGHT','DEL','Indira Gandhi'),
    ),aliases={'Bangalore':'Bengaluru'})


def planned(*, duplicate=False):
    edges=[NetworkEdge('Bengaluru','Delhi','TRAIN',100000,120)]
    if duplicate:edges.append(edges[0])
    paths=discover_paths(edges,'Bengaluru','Delhi').paths
    return plan_provider_queries(paths,DAY)


def test_opt_in_expands_real_graph_plan_and_preserves_source(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED','1')
    source=planned()
    expanded=resolve_query_plan(source,reviewed_registry())
    assert {(q.origin,q.destination) for q in expanded.plan.queries} == {
        ('SBC','NDLS'),('YPR','NDLS')}
    assert len(expanded.source_queries)==len(expanded.plan.queries)==2
    assert all(q.origin=='Bengaluru' and q.destination=='Delhi'
               for q in expanded.source_queries)
    assert len(expanded.plan.queries)<=source.budget


def test_terminal_fanout_is_deduplicated(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED','1')
    expanded=resolve_query_plan(planned(duplicate=True),reviewed_registry())
    keys=[(q.mode,q.origin,q.destination,q.journey_date) for q in expanded.plan.queries]
    assert len(keys)==len(set(keys))


def test_terminal_budget_overflow_fails_before_executor(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED','1')
    source=replace(planned(),budget=1)
    with pytest.raises(LocationResolutionError,match='budget'):
        resolve_query_plan(source,reviewed_registry())


def test_preview_identity_and_city_mapping_are_exact(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED','1')
    reg=reviewed_registry()
    resolved=resolve_query_plan(planned(),reg)
    query=next(q for q in resolved.plan.queries if q.origin=='YPR')
    depart=datetime(2027,1,5,9,tzinfo=IST)
    preview=OptionPreview(Mode.TRAIN,'fixture','T-YPR',query.origin,query.destination,
                          depart,depart+timedelta(hours=12),150000,depart,
                          availability_status='CONFIRMED')
    normalized=canonicalize_previews((preview,),reg)
    assert (normalized[0].origin_stop,normalized[0].destination_stop)==('rail:YPR','rail:NDLS')
    candidates=build_city_candidates(normalized,reg,'Bangalore','Delhi',max_legs=1)
    assert len(candidates)==1
    assert candidates[0]['intercity_fare_paise']==150000
    assert candidates[0]['legs'][0]['origin_stop']=='rail:YPR'
    assert candidates[0]['live_itinerary_verified'] is False


def test_unknown_provider_identity_is_rejected():
    reg=reviewed_registry()
    depart=datetime(2027,1,5,9,tzinfo=IST)
    bad=OptionPreview(Mode.TRAIN,'fixture','UNKNOWN','INVENTED','NDLS',depart,
                      depart+timedelta(hours=12),100000,depart,
                      availability_status='CONFIRMED')
    with pytest.raises(LocationResolutionError):
        canonicalize_previews((bad,),reg)


def test_three_mode_pipeline_still_works_with_flag_enabled(monkeypatch):
    # Existing fixture has one reviewed terminal per city/mode.
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED','1')
    result, queries=run()
    assert {q.mode for q in queries}=={'TRAIN','BUS','FLIGHT'}
    assert modes(result.routes[0])==(Mode.TRAIN,Mode.BUS,Mode.FLIGHT)
    assert not result.routes[0].verified_itinerary
