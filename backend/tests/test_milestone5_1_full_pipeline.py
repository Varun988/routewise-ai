"""Real System A/V2 pipeline with injected synthetic providers, no network."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI
from fastapi.testclient import TestClient

from test_api_three_mode_v0126 import config, call
from routewise.api.v2 import router as v2_router
from routewise.api.conversation_agents import router as agent_router
import routewise.api.conversation_agents as agent_api
import routewise.core.config as core_config
from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.session_store import SQLiteSessions


def _cached_config(store, counters):
    original = config()
    def wrap(name, adapter):
        def execute(**kwargs):
            counters[name] = counters.get(name, 0) + 1
            return tuple(replace(x, observed_at=datetime.now(timezone.utc) - timedelta(seconds=1))
                         for x in adapter(**kwargs))
        return execute
    guard = ProviderGuard({name: GuardPolicy(max_calls_per_window=20,
                                            max_calls_per_session=20)
                           for name in ('rail', 'bus', 'kiwi')},
                          enabled=True, inventory_cache=store)
    return replace(original, guard=guard,
                   rail_search=wrap('rail', original.rail_search),
                   bus_search=wrap('bus', original.bus_search),
                   flight_search=wrap('flight', original.flight_search))


def test_real_three_mode_v2_pipeline_retains_exact_transfer_cost():
    response = call(config())
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['routes']
    route = payload['routes'][0]
    assert [x['mode'] for x in route['legs']] == ['TRAIN', 'BUS', 'FLIGHT']
    assert route['total_fare_paise'] == 565000
    assert len([x for x in route['local_transfers'] if x is not None]) == 2
    assert payload['booking_guaranteed'] is False
    assert payload['optimality_guaranteed'] is False


def test_real_v2_reuses_bus_and_flight_inventory_across_guards():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite', ttl_seconds=60)
        counts = {}
        first = call(_cached_config(store, counts))
        assert first.status_code == 200, first.text
        assert first.json()['routes']
        before = dict(counts)
        second = call(_cached_config(store, counts))
        assert second.status_code == 200, second.text
        assert second.json()['routes']
        assert second.json()['search_coverage']['cached_provider_queries'] >= 1
        assert counts.get('bus', 0) == before.get('bus', 0)
        assert counts.get('flight', 0) == before.get('flight', 0)
        assert second.json()['routes'][0]['total_fare_paise'] == 565000


def test_agent_http_delegates_to_real_v2_and_preserves_refinement(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions',
                            SQLiteSessions(Path(tmp) / 'sessions.sqlite', ttl_seconds=604800))
        original_settings = core_config.get_settings
        monkeypatch.setattr(core_config, 'get_settings', lambda: original_settings().model_copy(
            update={'routewise_groq_enabled': False, 'routewise_langgraph_enabled': False}))
        app = FastAPI()
        app.include_router(v2_router)
        app.include_router(agent_router)
        app.state.routewise_v2 = config()
        client = TestClient(app)
        first = client.post('/api/v1/agent/chat', json={
            'message': 'Delhi to Bengaluru on 2027-01-20 cheapest',
            'execute_search': True})
        assert first.status_code == 200, first.text
        a = first.json()
        assert a['status'] == 'RESULTS'
        assert a['result']['routes']
        assert [x['mode'] for x in a['result']['routes'][0]['legs']] == [
            'TRAIN', 'BUS', 'FLIGHT']
        second = client.post('/api/v1/agent/chat', json={
            'message': 'Actually make it fastest',
            'session_id': a['session_id'], 'execute_search': True})
        assert second.status_code == 200, second.text
        b = second.json()
        assert b['status'] == 'RESULTS'
        assert b['intent']['priority'] == 'FASTEST'
        assert b['intent']['origin'] == a['intent']['origin']
        assert b['intent']['destination'] == a['intent']['destination']
        assert b['intent']['departure_date'] == a['intent']['departure_date']
        assert b['result']['routes']
        assert b['result']['booking_guaranteed'] is False
