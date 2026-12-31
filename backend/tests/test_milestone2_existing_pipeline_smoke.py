"""Offline smoke test reusing existing V1 synthetic pipeline fixtures."""
from test_three_mode_itineraries_v0118 import run, modes
from routewise.multimodal import Mode

def test_existing_three_mode_pipeline_runs_offline():
    result, queries = run()
    assert result.routes
    assert {q.mode for q in queries} == {'TRAIN', 'BUS', 'FLIGHT'}
    assert modes(result.routes[0]) == (Mode.TRAIN, Mode.BUS, Mode.FLIGHT)
    assert result.routes[0].verified_itinerary is False
