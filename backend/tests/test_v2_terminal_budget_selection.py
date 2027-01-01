"""Offline V2 terminal budget selection regression tests."""
from datetime import date
import pytest
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.location_registry import LocationRegistry, Stop, LocationResolutionError
from routewise.multi_terminal_resolution import (
    select_bounded_terminal_paths, expand_reviewed_terminal_queries)
from routewise.provider_query_planner import plan_provider_queries

DAY = date(2027, 1, 2)


def network():
    registry = LocationRegistry('budget-fixture', (
        Stop('air:BLR', 'Bengaluru', 'FLIGHT', 'BLR', 'Airport'),
        Stop('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Airport'),
        Stop('air:HYD', 'Hyderabad', 'FLIGHT', 'HYD', 'Airport'),
        Stop('bus:BLR:A', 'Bengaluru', 'BUS', 'BLR_A', 'A'),
        Stop('bus:BLR:B', 'Bengaluru', 'BUS', 'BLR_B', 'B'),
        Stop('bus:HYD:A', 'Hyderabad', 'BUS', 'HYD_A', 'A'),
        Stop('bus:HYD:B', 'Hyderabad', 'BUS', 'HYD_B', 'B'),
    ))
    edges = (
        NetworkEdge('Bengaluru', 'Delhi', 'FLIGHT', 100000, 120),
        NetworkEdge('Bengaluru', 'Hyderabad', 'BUS', 200000, 600),
        NetworkEdge('Hyderabad', 'Delhi', 'FLIGHT', 100000, 120),
    )
    paths = discover_paths(edges, 'Bengaluru', 'Delhi',
                           max_legs=3, max_results=10).paths
    return registry, paths


def test_complete_path_skipped_when_terminal_fanout_exceeds_remaining_budget():
    registry, paths = network()
    raw, resolved = select_bounded_terminal_paths(paths, DAY, registry,
                                                    max_queries=6)
    assert len(raw.selected_paths) == 1
    assert raw.skipped_paths == 1 and raw.truncated
    assert len(resolved.plan.queries) == 1
    assert resolved.plan.queries[0].mode == 'FLIGHT'
    assert len(resolved.source_queries) == len(resolved.plan.queries)
    assert len(resolved.plan.queries) <= 6


def test_strict_expander_still_fails_closed_on_overflow():
    registry, paths = network()
    raw = plan_provider_queries(paths, DAY, max_queries=6)
    with pytest.raises(LocationResolutionError, match='budget'):
        expand_reviewed_terminal_queries(raw, registry)


def test_enough_budget_accepts_both_complete_paths_and_deduplicates():
    registry, paths = network()
    raw, resolved = select_bounded_terminal_paths(paths, DAY, registry,
                                                    max_queries=10)
    assert len(raw.selected_paths) == 2
    assert not raw.truncated
    assert len(resolved.plan.queries) == 7
    keys = [(q.mode, q.origin, q.destination, q.journey_date)
            for q in resolved.plan.queries]
    assert len(keys) == len(set(keys))


def test_bad_terminal_identity_remains_fail_closed():
    registry, paths = network()
    bad = LocationRegistry('missing-hyd-flight', tuple(
        stop for stop in registry.stops if stop.stop_id != 'air:HYD'))
    with pytest.raises(LocationResolutionError):
        select_bounded_terminal_paths(paths, DAY, bad, max_queries=10)
