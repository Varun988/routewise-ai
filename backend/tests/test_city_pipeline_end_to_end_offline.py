"""Offline city pipeline integration: real graph/planner/candidate logic, fake provider boundary."""
from dataclasses import replace
from datetime import date
from types import SimpleNamespace
import routewise.multimodal_search_pipeline as pipeline
from routewise.journey_preferences import TravelPreferences
from routewise.graph_discovery import NetworkEdge

def network():
    return [
        NetworkEdge('Bengaluru', 'Delhi', 'TRAIN', 320000, 2400),
        NetworkEdge('Bengaluru', 'Mumbai', 'FLIGHT', 90000, 120),
        NetworkEdge('Mumbai', 'Delhi', 'TRAIN', 110000, 1200),
    ]
from test_city_preference_integration import REG, inventory

DAY = date(2027, 1, 5)

class FakeGuard:
    pass

def execution(*, failure=False):
    codes = {s.stop_id:s.provider_code for s in REG.stops}
    previews = tuple(replace(p, origin_stop=codes[p.origin_stop],
                             destination_stop=codes[p.destination_stop]) for p in inventory())
    return SimpleNamespace(inventory=previews, truncated=False,
                           failed=('SYNTHETIC_FAILURE',) if failure else (),
                           skipped=(), outcomes=(SimpleNamespace(status='OK'),))

def run(monkeypatch, *, failure=False):
    monkeypatch.setattr(pipeline, 'ProviderGuard', FakeGuard)
    def execute(plan, guard, **kwargs):
        pairs = {(q.mode, q.origin, q.destination) for q in plan.queries}
        assert ('TRAIN', 'SBC', 'NDLS') in pairs
        assert ('FLIGHT', 'BLR', 'BOM') in pairs
        assert ('TRAIN', 'MMCT', 'NDLS') in pairs
        return execution(failure=failure)
    monkeypatch.setattr(pipeline, 'execute_multimodal_plan', execute)
    return pipeline.search_multimodal_city_network(
        network(), origin='Bengaluru', destination='Delhi', journey_date=DAY,
        registry=REG, guard=FakeGuard(),
        preferences=TravelPreferences(max_duration_minutes=48*60,
                                      allow_unknown_availability=False),
        max_paths=10, max_queries=20, max_executions=20)

def test_city_pipeline_graph_plan_inventory_candidates(monkeypatch):
    result = run(monkeypatch)
    assert result.graph.paths
    assert result.plan.queries
    assert len(result.plan.queries) <= result.plan.budget
    assert result.city_candidates
    assert result.city_candidates[0]['intercity_fare_paise'] == 200000
    assert result.city_candidates[0]['local_transport_included'] is False
    assert result.city_candidates[0]['local_transfer_may_be_required'] is True
    assert result.city_candidates[0]['live_itinerary_verified'] is False
    assert 'LOCAL_TRANSFER_UNVERIFIED' in result.warnings
    assert 'CITY_CANDIDATES_NOT_VERIFIED_ITINERARIES' in result.warnings
    assert result.search_complete is True

def test_provider_failure_is_not_hidden(monkeypatch):
    result = run(monkeypatch, failure=True)
    assert result.search_complete is False
    assert 'PROVIDER_FAILURE' in result.warnings
