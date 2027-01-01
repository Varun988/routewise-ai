from datetime import date, datetime, timezone, timedelta
import pytest
from routewise.location_registry import Stop, LocationRegistry, LocationResolutionError
from routewise.provider_query_planner import ProviderQuery, QueryPlan
from routewise.location_pipeline_bridge import resolve_query_plan, canonicalize_previews, exact_endpoints
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode


def registry():
    return LocationRegistry('v1', [
        Stop('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Delhi airport'),
        Stop('air:BOM', 'Mumbai', 'FLIGHT', 'BOM', 'Mumbai airport'),
        Stop('rail:NDLS', 'Delhi', 'TRAIN', 'NDLS', 'New Delhi station'),
        Stop('rail:DLI', 'Delhi', 'TRAIN', 'DLI', 'Old Delhi station'),
        Stop('rail:BCT', 'Mumbai', 'TRAIN', 'BCT', 'Mumbai station'),
    ])


def plan(*queries):
    return QueryPlan(tuple(queries), (), 0, False, 20)


def q(mode, a, b):
    return ProviderQuery(mode, a, b, date(2027, 1, 2), False)


def test_flight_query_resolves():
    result = resolve_query_plan(plan(q('FLIGHT','Delhi','Mumbai')), registry())
    assert (result.plan.queries[0].origin, result.plan.queries[0].destination) == ('DEL','BOM')
    assert result.source_queries[0].origin == 'Delhi'


def test_rail_city_ambiguity_fails_before_execution(monkeypatch):
    monkeypatch.setenv("ROUTEWISE_MULTI_TERMINAL_ENABLED", "false")
    with pytest.raises(LocationResolutionError, match='Ambiguous'):
        resolve_query_plan(plan(q('TRAIN','Delhi','Mumbai')), registry())


def test_explicit_rail_stop_resolves():
    result = resolve_query_plan(plan(q('TRAIN','rail:NDLS','rail:BCT')), registry())
    assert (result.plan.queries[0].origin,result.plan.queries[0].destination) == ('NDLS','BCT')


def test_unknown_city_fails():
    with pytest.raises(LocationResolutionError):
        resolve_query_plan(plan(q('FLIGHT','Atlantis','Mumbai')), registry())


def test_deduplicated_resolved_aliases():
    result = resolve_query_plan(plan(q('FLIGHT','Delhi','Mumbai'),q('FLIGHT','air:DEL','air:BOM')), registry())
    assert len(result.plan.queries) == 1


def test_exact_endpoint_requires_unambiguous_city():
    with pytest.raises(LocationResolutionError, match='Ambiguous'):
        exact_endpoints(registry(),'Delhi','Mumbai')
    assert exact_endpoints(registry(),'air:DEL','air:BOM') == ('air:DEL','air:BOM')


def test_preview_codes_canonicalized():
    start = datetime(2027,1,2,10,tzinfo=timezone(timedelta(hours=5,minutes=30)))
    preview = OptionPreview(mode=Mode.FLIGHT, provider='kiwi', service_id='f1',
        origin_stop='DEL',destination_stop='BOM',departure=start,
        arrival=start+timedelta(hours=2),fare_paise=300000,observed_at=start)
    converted = canonicalize_previews((preview,), registry())
    assert (converted[0].origin_stop,converted[0].destination_stop) == ('air:DEL','air:BOM')
    assert preview.origin_stop == 'DEL'


def test_unknown_preview_stop_rejected():
    start = datetime(2027,1,2,10,tzinfo=timezone(timedelta(hours=5,minutes=30)))
    preview = OptionPreview(mode=Mode.FLIGHT, provider='kiwi', service_id='f1',
        origin_stop='XXX',destination_stop='BOM',departure=start,
        arrival=start+timedelta(hours=2),fare_paise=300000,observed_at=start)
    with pytest.raises(LocationResolutionError):
        canonicalize_previews((preview,), registry())


# ROUTEWISE_4F_MULTI_TERMINAL_POSITIVE_TEST
def test_4f_multi_terminal_expands_reviewed_rail_within_budget(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED', 'true')
    result = resolve_query_plan(plan(q('TRAIN', 'Delhi', 'Mumbai')), registry())
    assert {(x.origin, x.destination) for x in result.plan.queries} == {
        ('NDLS', 'BCT'), ('DLI', 'BCT')}
    assert len(result.source_queries) == 2


def test_4f_multi_terminal_budget_fails_before_execution(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_MULTI_TERMINAL_ENABLED', 'true')
    limited = QueryPlan((q('TRAIN', 'Delhi', 'Mumbai'),), (), 0, False, 1)
    with pytest.raises(LocationResolutionError, match='budget'):
        resolve_query_plan(limited, registry())
