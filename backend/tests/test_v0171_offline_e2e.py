"""v0.17.1: real backend pipeline, synthetic provider-shaped fixtures only.

No actual rail, AbhiBus, or Kiwi calls. Local transport is not priced by the
supplemental city-level candidate view; connection feasibility is unverified.
"""
from dataclasses import replace
from routewise.location_pipeline_bridge import canonicalize_previews
from routewise.city_level_recommendations import build_city_candidates
from routewise.multimodal import Mode
from routewise.journey_preferences import TravelPreferences
from test_three_mode_itineraries_v0118 import (
    run, inventory, registry, when, modes,
)


def test_actual_graph_plan_executor_three_mode_pipeline():
    result, queries = run()
    assert {q.mode for q in queries} == {'TRAIN', 'BUS', 'FLIGHT'}
    assert modes(result.routes[0]) == (Mode.TRAIN, Mode.BUS, Mode.FLIGHT)
    assert result.routes[0].total_fare_paise == 360000
    assert any(len(route.legs) == 1 for route in result.routes)


def test_city_candidates_rank_intercity_only_and_flag_local_transfer():
    reg = registry()
    normalized = canonicalize_previews(inventory(), reg)
    routes = build_city_candidates(normalized, reg, 'A', 'D', max_legs=3)
    assert routes
    cheapest = routes[0]
    assert cheapest['intercity_fare_paise'] == 330000
    assert [leg['mode'] for leg in cheapest['legs']] == ['TRAIN', 'BUS', 'FLIGHT']
    assert cheapest['local_transport_included'] is False
    assert cheapest['local_transfer_may_be_required'] is True
    assert cheapest['connection_feasibility_verified'] is False
    assert cheapest['live_itinerary_verified'] is False


def test_city_candidate_max_legs_and_results_are_strict():
    reg = registry()
    normalized = canonicalize_previews(inventory(), reg)
    one = build_city_candidates(normalized, reg, 'A', 'D', max_legs=1, max_results=1)
    assert len(one) == 1
    assert len(one[0]['legs']) == 1
    limited = build_city_candidates(normalized, reg, 'A', 'D', max_legs=2, max_results=1)
    assert len(limited) <= 1
    assert all(len(r['legs']) <= 2 for r in limited)


def test_city_candidate_waitlist_excluded():
    reg = registry()
    records = list(inventory())
    records[0] = replace(records[0], availability_status='WAITLIST')
    normalized = canonicalize_previews(records, reg)
    routes = build_city_candidates(normalized, reg, 'A', 'D', max_legs=3)
    assert not any(any(leg['service_id'] == 'T1' for leg in route['legs']) for route in routes)


def test_provider_failure_marks_pipeline_incomplete():
    result, _ = run(failed=1)
    assert not result.complete
    assert 'PROVIDER_FAILURE' in result.warnings
