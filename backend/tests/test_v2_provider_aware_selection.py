"""Provider availability is a complete-path gate, not a graph mutation."""
from datetime import date
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.location_registry import LocationRegistry, Stop
from routewise.multi_terminal_resolution import select_bounded_terminal_paths

DAY = date(2027, 1, 2)


def setup():
    registry = LocationRegistry('availability-fixture', (
        Stop('air:BLR', 'Bengaluru', 'FLIGHT', 'BLR', 'Airport'),
        Stop('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Airport'),
        Stop('air:HYD', 'Hyderabad', 'FLIGHT', 'HYD', 'Airport'),
        Stop('bus:BLR', 'Bengaluru', 'BUS', 'BLR_BUS', 'Bus'),
        Stop('bus:HYD', 'Hyderabad', 'BUS', 'HYD_BUS', 'Bus'),
    ))
    edges = (
        NetworkEdge('Bengaluru', 'Delhi', 'FLIGHT', 100000, 120),
        NetworkEdge('Bengaluru', 'Hyderabad', 'BUS', 20000, 600),
        NetworkEdge('Hyderabad', 'Delhi', 'FLIGHT', 50000, 120),
    )
    paths = discover_paths(edges, 'Bengaluru', 'Delhi', max_legs=3).paths
    return registry, paths


def test_disabled_flight_skips_both_complete_paths_without_bus_fragment():
    registry, paths = setup()
    raw, resolved = select_bounded_terminal_paths(
        paths, DAY, registry, max_queries=6, available_modes={'BUS'})
    assert len(paths) == 2
    assert not raw.selected_paths
    assert raw.skipped_paths == 2 and raw.truncated
    assert resolved.plan.queries == ()


def test_enabled_flight_keeps_full_paths_and_exact_provider_codes():
    registry, paths = setup()
    raw, resolved = select_bounded_terminal_paths(
        paths, DAY, registry, max_queries=6,
        available_modes={'BUS', 'FLIGHT'})
    assert len(raw.selected_paths) == 2
    assert not raw.truncated
    assert {q.mode for q in resolved.plan.queries} == {'BUS', 'FLIGHT'}
    assert len(resolved.plan.queries) == 4
    assert len(resolved.source_queries) == len(resolved.plan.queries)


def test_empty_availability_does_not_invent_routes_or_queries():
    registry, paths = setup()
    raw, resolved = select_bounded_terminal_paths(
        paths, DAY, registry, max_queries=6, available_modes=set())
    assert raw.skipped_paths == 2
    assert not resolved.plan.queries


def test_legacy_selector_behavior_preserved_when_availability_unspecified():
    registry, paths = setup()
    raw, resolved = select_bounded_terminal_paths(paths, DAY, registry,
                                                    max_queries=6)
    assert len(raw.selected_paths) == 2
    assert len(resolved.plan.queries) == 4
