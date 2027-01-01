"""Offline curated bus route/date preflight tests."""
from datetime import date
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.location_registry import LocationRegistry, Stop
from routewise.multi_terminal_resolution import (
    select_bounded_terminal_paths, path_has_curated_bus_coverage)

DAY = date(2027, 1, 5)
COVERAGE = frozenset({('bengaluru', 'hyderabad', DAY.isoformat())})


def setup():
    reg = LocationRegistry('curated-test', (
        Stop('bus:BLR', 'Bengaluru', 'BUS', 'BLR_BUS', 'Bus'),
        Stop('bus:HYD', 'Hyderabad', 'BUS', 'HYD_BUS', 'Bus'),
    ))
    paths = discover_paths((NetworkEdge('Bengaluru', 'Hyderabad', 'BUS',
                                        50000, 600),),
                           'Bengaluru', 'Hyderabad').paths
    return reg, paths


def test_matching_selection_is_eligible_not_verified():
    reg, paths = setup()
    raw, resolved = select_bounded_terminal_paths(
        paths, DAY, reg, max_queries=6, available_modes={'BUS'},
        curated_bus_coverage=COVERAGE)
    assert len(raw.selected_paths) == 1
    assert len(resolved.plan.queries) == 1
    assert resolved.plan.queries[0].origin == 'BLR_BUS'


def test_other_date_is_excluded_before_provider_execution():
    reg, paths = setup()
    raw, resolved = select_bounded_terminal_paths(
        paths, date(2027, 1, 2), reg, max_queries=6,
        available_modes={'BUS'}, curated_bus_coverage=COVERAGE)
    assert raw.skipped_paths == 1 and raw.truncated
    assert resolved.plan.queries == ()


def test_other_route_is_not_covered():
    reg, paths = setup()
    assert not path_has_curated_bus_coverage(
        paths[0], DAY, frozenset({('delhi','hyderabad',DAY.isoformat())}))


def test_unknown_coverage_preserves_injected_adapter_behavior():
    reg, paths = setup()
    raw, resolved = select_bounded_terminal_paths(
        paths, date(2027, 1, 2), reg, max_queries=6,
        available_modes={'BUS'}, curated_bus_coverage=None)
    assert len(resolved.plan.queries) == 1


# ROUTEWISE_V2_CURATED_COVERAGE_CLOSURE_TESTS
from datetime import timedelta
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.providers.persistent_budget import PersistentCreditLedger
from routewise.located_multimodal_pipeline import search_located_network


def test_mixed_mode_unsupported_onward_bus_rejects_whole_path():
    reg = LocationRegistry('mixed-coverage', (
        Stop('air:BLR', 'Bengaluru', 'FLIGHT', 'BLR', 'Airport'),
        Stop('air:HYD', 'Hyderabad', 'FLIGHT', 'HYD', 'Airport'),
        Stop('bus:HYD', 'Hyderabad', 'BUS', 'HYD_BUS', 'Bus'),
        Stop('bus:DEL', 'Delhi', 'BUS', 'DEL_BUS', 'Bus'),
    ))
    paths = discover_paths((
        NetworkEdge('Bengaluru', 'Hyderabad', 'FLIGHT', 50000, 90),
        NetworkEdge('Hyderabad', 'Delhi', 'BUS', 70000, 800),
    ), 'Bengaluru', 'Delhi', max_legs=2).paths
    raw, resolved = select_bounded_terminal_paths(
        paths, DAY, reg, max_queries=10,
        available_modes={'FLIGHT', 'BUS'}, curated_bus_coverage=COVERAGE)
    assert raw.skipped_paths == 1
    assert raw.selected_paths == ()
    assert resolved.plan.queries == ()


def test_onward_bus_queries_only_use_reviewed_date():
    reg = LocationRegistry('onward-coverage', (
        Stop('air:BLR', 'Bengaluru', 'FLIGHT', 'BLR', 'Airport'),
        Stop('air:HYD', 'Hyderabad', 'FLIGHT', 'HYD', 'Airport'),
        Stop('bus:HYD', 'Hyderabad', 'BUS', 'HYD_BUS', 'Bus'),
        Stop('bus:DEL', 'Delhi', 'BUS', 'DEL_BUS', 'Bus'),
    ))
    paths = discover_paths((
        NetworkEdge('Bengaluru', 'Hyderabad', 'FLIGHT', 50000, 90),
        NetworkEdge('Hyderabad', 'Delhi', 'BUS', 70000, 800),
    ), 'Bengaluru', 'Delhi', max_legs=2).paths
    covered = frozenset({('hyderabad', 'delhi', (DAY + timedelta(days=1)).isoformat())})
    raw, resolved = select_bounded_terminal_paths(
        paths, DAY, reg, max_queries=10,
        available_modes={'FLIGHT', 'BUS'}, curated_bus_coverage=covered)
    assert len(raw.selected_paths) == 1
    bus = [q for q in resolved.plan.queries if q.mode == 'BUS']
    assert len(bus) == 1
    assert bus[0].journey_date == DAY + timedelta(days=1)
    assert all(q.journey_date != DAY for q in bus)


def test_excluded_bus_uses_no_adapter_and_no_persistent_credit(tmp_path, monkeypatch):
    from routewise.core import config as config_module
    from types import SimpleNamespace
    monkeypatch.setattr(config_module, 'get_settings', lambda: SimpleNamespace(
        routewise_multi_terminal_enabled=False))
    reg, _ = setup()
    ledger = PersistentCreditLedger(
        tmp_path / 'excluded.sqlite', max_calls_per_search=4,
        max_credits_per_search=4, max_calls_daily=10,
        max_credits_daily=10, max_calls_monthly=20,
        max_credits_monthly=20)
    guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=10,
        max_calls_per_session=10)}, enabled=True,
        persistent_ledger=ledger, search_id='curated-excluded',
        persistent_providers=frozenset({'bus'}))
    calls = []
    result = search_located_network(
        (NetworkEdge('Bengaluru', 'Hyderabad', 'BUS', 50000, 600),),
        registry=reg, origin='Bengaluru', destination='Hyderabad',
        journey_date=date(2027, 1, 2), guard=guard,
        bus_search=lambda **kwargs: calls.append(kwargs) or (),
        curated_bus_coverage=COVERAGE)
    assert calls == []
    assert result.plan.queries == ()
    assert result.execution.attempted == 0
    assert ledger.snapshot('curated-excluded', 'bus')[0].calls == 0
    assert ledger.snapshot('curated-excluded', 'bus')[0].credits == 0
    assert 'CURATED_BUS_COVERAGE_UNAVAILABLE' in result.warnings


# ROUTEWISE_V2_EXECUTION_REPORTING_PHASE_A_TESTS
from routewise.provider_query_planner import QueryPlan, ProviderQuery
from routewise.provider_coordinator import execute_query_plan
from routewise.multimodal_provider_coordinator import execute_multimodal_plan


def test_planning_exclusion_is_not_execution_truncation():
    plan = QueryPlan((), (), 1, True, 6)
    guard = ProviderGuard({'bus': GuardPolicy()}, enabled=False)
    for execute in (execute_query_plan, execute_multimodal_plan):
        result = execute(plan, guard)
        assert result.attempted == 0
        assert result.skipped == 0
        assert result.truncated is False
        assert result.outcomes == ()


def test_unavailable_provider_does_not_exhaust_execution_budget():
    q = ProviderQuery('BUS', 'AAA', 'BBB', DAY, False)
    plan = QueryPlan((q,), (), 0, False, 6)
    guard = ProviderGuard({'bus': GuardPolicy()}, enabled=False)
    result = execute_multimodal_plan(plan, guard)
    assert result.attempted == 0
    assert result.skipped == 1
    assert result.outcomes[0].status == 'PROVIDER_UNAVAILABLE'
    assert result.truncated is False


def test_empty_inventory_is_success_not_failure_or_truncation():
    q = ProviderQuery('BUS', 'AAA', 'BBB', DAY, False)
    plan = QueryPlan((q,), (), 0, False, 6)
    guard = ProviderGuard({'bus': GuardPolicy()}, enabled=True)
    calls = []
    result = execute_multimodal_plan(
        plan, guard, bus_search=lambda **kwargs: calls.append(kwargs) or ())
    assert len(calls) == 1
    assert result.attempted == 1
    assert result.failed == 0
    assert result.inventory == ()
    assert result.outcomes[0].status == 'OK'
    assert result.truncated is False


def test_execution_budget_skip_sets_truncation():
    queries = (
        ProviderQuery('BUS', 'AAA', 'BBB', DAY, False),
        ProviderQuery('BUS', 'AAA', 'CCC', DAY, False),
    )
    plan = QueryPlan(queries, (), 0, False, 6)
    guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_session=10)}, enabled=True)
    calls = []
    result = execute_multimodal_plan(
        plan, guard, bus_search=lambda **kwargs: calls.append(kwargs) or (),
        max_executions=1)
    assert len(calls) == 1
    assert result.attempted == 1
    assert result.skipped == 1
    assert result.failed == 0
    assert [o.status for o in result.outcomes] == ['OK', 'BUDGET_SKIPPED']
    assert result.truncated is True
