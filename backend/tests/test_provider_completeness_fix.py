from datetime import date

from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, Stop
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.located_multimodal_pipeline import search_located_network


def setup_network():
    registry = LocationRegistry(
        "provider-completeness-test",
        (
            Stop("bus:DEL", "Delhi", "BUS", "DEL", "DEL"),
            Stop("bus:JP", "Jaipur", "BUS", "JP", "JP"),
        ),
    )

    edges = (
        NetworkEdge("Delhi", "Jaipur", "BUS", 50000, 360),
    )

    guard = ProviderGuard(
        {"bus": GuardPolicy()},
        enabled=True,
    )

    return registry, edges, guard


def run_search(bus_search):
    registry, edges, guard = setup_network()

    return search_located_network(
        edges,
        registry=registry,
        origin="Delhi",
        destination="Jaipur",
        journey_date=date(2027, 1, 20),
        guard=guard,
        bus_search=bus_search,
    )


def test_provider_failure_marks_search_incomplete():
    def failing_search(**kwargs):
        raise RuntimeError("Simulated provider failure")

    result = run_search(failing_search)

    assert result.complete is False
    assert "PROVIDER_QUERY_FAILED" in result.warnings
    assert result.execution.failed >= 1


def test_missing_provider_marks_search_incomplete():
    result = run_search(None)

    assert result.complete is False
    assert "PROVIDER_UNAVAILABLE" in result.warnings


def test_empty_inventory_is_not_provider_failure():
    result = run_search(lambda **kwargs: ())

    assert "PROVIDER_QUERY_FAILED" not in result.warnings
    assert result.execution.failed == 0

    assert any(outcome.status == "OK" for outcome in result.execution.outcomes)
