"""Offline integration: real coordinator + guard + SQLite, and HTTP reporting.

System A is replaced only in the HTTP contract test; do not treat this as a
live provider or full graph-planning end-to-end demonstration.
"""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routewise.api.v2 import router
from routewise.api.v2_config import load_v2_config
from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.multimodal import Mode
from routewise.multimodal_provider_coordinator import execute_multimodal_plan
from routewise.option_previews import OptionPreview
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_query_planner import ProviderQuery, QueryPlan


def _query():
    return ProviderQuery('BUS', 'bengaluru', 'delhi', date(2027, 1, 5), False)


def _preview(now):
    depart = datetime(2027, 1, 5, 8, tzinfo=timezone.utc)
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B-1', 'BUS-A', 'BUS-B',
                         depart, depart + timedelta(hours=8), 125000, now,
                         availability_status='UNCONFIRMED')


def _guard(store):
    return ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20,
                                            max_calls_per_session=20)},
                         enabled=True, inventory_cache=store)


def _plan():
    return QueryPlan((_query(),), (), 0, False, 1)


def test_coordinator_reuses_inventory_across_guard_instances():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite',
                                     ttl_seconds=60, clock=lambda: now)
        calls = []
        def bus_search(**kwargs):
            calls.append(kwargs)
            return (_preview(now),)
        a = execute_multimodal_plan(_plan(), _guard(store), bus_search=bus_search)
        b = execute_multimodal_plan(_plan(), _guard(store), bus_search=bus_search)
        assert a.outcomes[0].status == b.outcomes[0].status == 'OK'
        assert not a.outcomes[0].from_cache and b.outcomes[0].from_cache
        assert len(calls) == 1
        assert b.inventory == a.inventory


def test_expiration_triggers_new_guarded_coordinator_call():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    current = [now]
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite',
                                     ttl_seconds=60, clock=lambda: current[0])
        calls = []
        def bus_search(**kwargs):
            calls.append(kwargs)
            return (_preview(current[0]),)
        execute_multimodal_plan(_plan(), _guard(store), bus_search=bus_search)
        current[0] += timedelta(seconds=61)
        result = execute_multimodal_plan(_plan(), _guard(store), bus_search=bus_search)
        assert len(calls) == 2
        assert result.outcomes[0].from_cache is False


def test_fastapi_search_coverage_exposes_cache_hit():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    network = Path(__file__).resolve().parents[1] / 'data/external/multimodal_research/v2_mixed_mode_candidate.json'
    config = load_v2_config(network)
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite',
                                     ttl_seconds=60, clock=lambda: now)
        calls = []
        def bus_search(**kwargs):
            calls.append(kwargs)
            return (_preview(now),)
        app = FastAPI()
        app.include_router(router)
        app.state.routewise_v2 = replace(config, guard=_guard(store))
        def fake_system_a(*args, **kwargs):
            report = execute_multimodal_plan(_plan(), kwargs['guard'], bus_search=bus_search)
            result = SimpleNamespace(complete=True, warnings=(), plan=_plan(),
                execution=report, routes=(), conditional_routes=(),
                city_connection_candidates=(), intercity_comparisons=())
            return None, SimpleNamespace(cities=()), result
        with patch('routewise.api.system_a_integration.search_with_system_a', fake_system_a), \
             patch('routewise.api.v2.build_preferred_city_candidates', return_value=[]), \
             patch('routewise.api.v2.summarize_plan', return_value={}), \
             patch('routewise.api.v2.highlight_options', return_value=[]):
            client = TestClient(app)
            body = {'origin': 'bengaluru', 'destination': 'delhi',
                    'departure_date': '2027-01-05'}
            first = client.post('/api/v1/search-v2', json=body)
            second = client.post('/api/v1/search-v2', json=body)
        assert first.status_code == second.status_code == 200
        assert first.json()['search_coverage']['cached_provider_queries'] == 0
        assert second.json()['search_coverage']['cached_provider_queries'] == 1
        assert len(calls) == 1
        assert second.json()['live_verified'] is False


def test_no_provider_config_does_not_trigger_live_calls():
    from routewise.api.v2_config import load_v2_config
    network = Path(__file__).resolve().parents[1] / 'data/external/multimodal_research/v2_mixed_mode_candidate.json'
    config = load_v2_config(network)
    assert config.guard.enabled is False
    assert config.flight_search is None
    assert config.bus_search is None
    assert config.rail_search is None
