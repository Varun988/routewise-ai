"""HTTP agent tests with controlled V2 stub and SQLite sessions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
import routewise.api.conversation_agents as agent_api
import routewise.core.config as core_config
from routewise.session_store import SQLiteSessions
import pytest


@pytest.fixture(autouse=True)
def _disable_llm_for_offline_tests(monkeypatch):
    original = core_config.get_settings
    monkeypatch.setattr(core_config, 'get_settings', lambda: original().model_copy(
        update={'routewise_langgraph_enabled': False, 'routewise_groq_enabled': False}))


def _app(calls):
    app = FastAPI()
    @app.post('/api/v1/search-v2')
    def v2_stub(intent: dict):
        calls.append(dict(intent))
        return {'routes': [], 'conditional_routes': [],
                'live_verified': False, 'booking_guaranteed': False,
                'optimality_guaranteed': False,
                'search_coverage': {'cached_provider_queries': 1 if len(calls) > 1 else 0,
                                    'planned_queries': 2}}
    app.include_router(agent_api.router)
    return app


def _sessions(path):
    return SQLiteSessions(path, ttl_seconds=604800)


def test_http_followup_preserves_trip_and_changes_priority(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions', _sessions(Path(tmp) / 'sessions.sqlite'))
        calls = []
        client = TestClient(_app(calls))
        first = client.post('/api/v1/agent/chat', json={
            'message': 'Bengaluru to Delhi on 2027-01-05 cheapest', 'execute_search': True})
        assert first.status_code == 200, first.text
        a = first.json()
        assert a['status'] == 'RESULTS'
        assert a['intent']['priority'] == 'CHEAPEST'
        second = client.post('/api/v1/agent/chat', json={
            'message': 'Actually make it fastest', 'session_id': a['session_id'],
            'execute_search': True})
        assert second.status_code == 200, second.text
        b = second.json()
        assert b['session_id'] == a['session_id']
        assert b['status'] == 'RESULTS'
        assert b['intent']['priority'] == 'FASTEST'
        assert b['intent']['origin'] == a['intent']['origin']
        assert b['intent']['destination'] == a['intent']['destination']
        assert b['intent']['departure_date'] == a['intent']['departure_date']
        assert len(calls) == 2
        assert calls[0]['priority'] == 'CHEAPEST'
        assert calls[1]['priority'] == 'FASTEST'
        assert '1 provider query result(s) reused' in b['explanation']
        assert b['result']['live_verified'] is False


def test_session_survives_store_reinitialization(monkeypatch):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'sessions.sqlite'
        monkeypatch.setattr(agent_api, 'sessions', _sessions(path))
        calls = []
        client = TestClient(_app(calls))
        first = client.post('/api/v1/agent/chat', json={
            'message': 'Bengaluru to Delhi on 2027-01-05 cheapest'})
        assert first.status_code == 200, first.text
        key = first.json()['session_id']
        # Simulate a new application process opening the same SQLite file.
        monkeypatch.setattr(agent_api, 'sessions', _sessions(path))
        second = client.post('/api/v1/agent/chat', json={
            'message': 'fastest', 'session_id': key})
        assert second.status_code == 200, second.text
        assert second.json()['intent']['priority'] == 'FASTEST'
        assert second.json()['intent']['departure_date'] == '2027-01-05'
        assert calls == []


def test_unknown_session_is_rejected(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions', _sessions(Path(tmp) / 'sessions.sqlite'))
        client = TestClient(_app([]))
        response = client.post('/api/v1/agent/chat', json={
            'message': 'fastest', 'session_id': 'nonexistent-session'})
        assert response.status_code == 404


def test_no_search_flag_never_invokes_v2(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions', _sessions(Path(tmp) / 'sessions.sqlite'))
        calls = []
        client = TestClient(_app(calls))
        response = client.post('/api/v1/agent/chat', json={
            'message': 'Bengaluru to Delhi on 2027-01-05 cheapest',
            'execute_search': False})
        assert response.status_code == 200, response.text
        assert response.json()['status'] == 'READY'
        assert response.json()['searched'] is False
        assert calls == []


def test_http_clarification_then_refinement_and_budget_removal(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions', _sessions(Path(tmp) / 'sessions.sqlite'))
        calls = []
        client = TestClient(_app(calls))
        first = client.post('/api/v1/agent/chat', json={'message': 'hello', 'execute_search': True})
        assert first.status_code == 200, first.text
        a = first.json()
        assert a['status'] == 'NEEDS_INPUT' and not a['searched']
        assert set(a['missing']) == {'origin','destination','departure_date'}
        assert a['intent_source'] == 'DETERMINISTIC'
        assert calls == []
        second = client.post('/api/v1/agent/chat', json={
            'session_id': a['session_id'],
            'message': 'Bangalore to Delhi on 2027-01-05 only trains and flights under Rs 3000',
            'execute_search': True})
        assert second.status_code == 200, second.text
        b = second.json()
        assert b['status'] == 'RESULTS'
        assert b['intent']['allowed_modes'] == ['TRAIN', 'FLIGHT']
        assert b['intent']['max_fare_paise'] == 300000
        third = client.post('/api/v1/agent/chat', json={
            'session_id': b['session_id'], 'message': 'forget the budget, fastest',
            'execute_search': True})
        assert third.status_code == 200, third.text
        c = third.json()
        assert c['status'] == 'RESULTS' and c['intent']['priority'] == 'FASTEST'
        assert 'max_fare_paise' not in c['intent']
        assert c['intent']['origin'] == 'Bengaluru'
        assert len(calls) == 2


def test_http_no_modes_returns_validation_error_and_no_search(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions', _sessions(Path(tmp) / 'sessions.sqlite'))
        calls = []
        response = TestClient(_app(calls)).post('/api/v1/agent/chat', json={
            'message': 'no trains no buses no flights', 'execute_search': True})
        assert response.status_code == 422
        assert calls == []


def test_http_search_failure_does_not_invent_routes(monkeypatch):
    from fastapi.responses import JSONResponse
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api, 'sessions', _sessions(Path(tmp) / 'sessions.sqlite'))
        app = FastAPI()
        @app.post('/api/v1/search-v2')
        def unavailable(intent: dict):
            return JSONResponse(status_code=503, content={'detail':'provider disabled'})
        app.include_router(agent_api.router)
        response = TestClient(app).post('/api/v1/agent/chat', json={
            'message':'Bangalore to Delhi on 2027-01-05', 'execute_search':True})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['status'] == 'SEARCH_FAILED' and data['http_status'] == 503
        assert 'result' not in data and 'explanation' not in data


def test_groq_stub_invalid_output_falls_back_in_unified_graph(monkeypatch):
    import asyncio
    from routewise.unified_agent_workflow import run_agent
    def invalid(message, previous):
        return ({'origin':'Bengaluru', 'destination':'Delhi',
                 'departure_date':'2027-01-05', 'allowed_modes':['BOAT']}, [])
    state = asyncio.run(run_agent('Bangalore to Delhi on 2027-01-05',
                                  intent_resolver=invalid, execute_search=False))
    assert state['status'] == 'READY'
    assert state['intent_source'] == 'DETERMINISTIC_FALLBACK'
    assert not state['searched']
