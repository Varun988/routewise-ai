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


# ROUTEWISE_AGENT_EVIDENCE_EXPLANATION_PHASE_A
def test_explain_waitlisted_train_without_inventing_route():
    from routewise.conversation_agents import explain
    result = {
        'routes': [], 'conditional_routes': [],
        'rail_discovery': [{'kind':'TRAIN','train_number':'12958',
            'availability_category':'WAITLIST','availability_status':'GNWL214/WL112',
            'availability_exclusion':'WAITLIST','availability_eligible':False,
            'availability_cached':False}],
        'provider_coverage':{'outcome_counts':{'NO_ELIGIBLE_INVENTORY':1}},
        'warnings':['NO_FEASIBLE_ROUTES','CITY_ACCESS_EGRESS_NOT_PRICED']}
    text = explain(result)
    assert '12958' in text and 'GNWL214/WL112' in text
    assert 'waitlisted' in text and 'no eligible inventory' in text
    assert '0 standard route(s)' in text and 'not guaranteed' in text

def test_explain_real_v2_duration_and_exact_legs():
    from routewise.conversation_agents import explain
    result = {'routes':[{'total_fare_paise':170000,'duration_minutes':185,
        'legs':[{'mode':'TRAIN','service_id':'12958',
                 'origin_stop':'rail:NDLS','destination_stop':'rail:SBIB'}],
        'local_transfers':[]}], 'conditional_routes':[]}
    text = explain(result)
    assert 'INR 1,700.00' in text and '3h 5m' in text
    assert 'rail:NDLS to rail:SBIB' in text

def test_explain_failed_provider_is_not_no_inventory():
    from routewise.conversation_agents import explain
    text = explain({'routes': [], 'provider_coverage':{'outcome_counts':{'FAILED':1}},
                    'warnings':['PROVIDER_QUERY_FAILED']})
    assert '1 provider query result(s) failed' in text
    assert 'no eligible inventory' not in text


# ROUTEWISE_EVIDENCE_B2
def test_b2_question_reads_sqlite_without_provider_call(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api,'sessions',_sessions(Path(tmp)/'s.sqlite'))
        calls=[]
        app=FastAPI()
        @app.post('/api/v1/search-v2')
        def stub(intent:dict):
            calls.append(intent)
            return {'routes':[{'total_fare_paise':120000,'duration_minutes':180}],
                    'rail_discovery':[{'kind':'TRAIN','train_number':'12958',
                         'availability_category':'WAITLIST','availability_exclusion':'WAITLIST'}],
                    'provider_coverage':{'outcome_counts':{'NO_ELIGIBLE_INVENTORY':1}}}
        app.include_router(agent_api.router)
        client=TestClient(app)
        first=client.post('/api/v1/agent/chat',json={'message':'Bengaluru to Delhi on 2027-01-05',
                                                    'execute_search':True})
        assert first.status_code==200,first.text
        key=first.json()['session_id']
        second=client.post('/api/v1/agent/chat',json={'message':'why was train 12958 excluded?',
                                                     'session_id':key,'execute_search':True})
        assert second.status_code==200,second.text
        assert second.json()['status']=='EVIDENCE_ANSWER'
        assert second.json()['searched'] is False
        assert 'waitlisted' in second.json()['explanation']
        assert len(calls)==1
        third=client.post('/api/v1/agent/chat',json={'message':'which was the cheapest route?',
                                                    'session_id':key})
        assert third.json()['status']=='EVIDENCE_ANSWER'
        assert 'INR 1,200.00' in third.json()['explanation']
        assert len(calls)==1

def test_b2_no_evidence_does_not_trigger_search(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api,'sessions',_sessions(Path(tmp)/'s.sqlite'))
        calls=[]
        client=TestClient(_app(calls))
        first=client.post('/api/v1/agent/chat',json={'message':'Bengaluru to Delhi on 2027-01-05'})
        key=first.json()['session_id']
        second=client.post('/api/v1/agent/chat',json={'message':'why was train 12958 excluded?',
                                                     'session_id':key,'execute_search':True})
        assert second.status_code==200,second.text
        assert second.json()['status']=='EVIDENCE_UNAVAILABLE'
        assert second.json()['searched'] is False
        assert calls==[]


# ROUTEWISE_AGENT_CONFIG_RELIABILITY
def test_agent_evidence_write_failure_preserves_success(monkeypatch):
    with TemporaryDirectory() as tmp:
        store=_sessions(Path(tmp)/'s.sqlite')
        def failed_write(*args,**kwargs):
            raise OSError('simulated disk failure: should not leak')
        monkeypatch.setattr(store,'save_evidence',failed_write)
        monkeypatch.setattr(agent_api,'sessions',store)
        calls=[]
        response=TestClient(_app(calls)).post('/api/v1/agent/chat',json={
            'message':'Bengaluru to Delhi on 2027-01-05', 'execute_search':True})
        assert response.status_code==200,response.text
        data=response.json()
        assert data['status']=='RESULTS' and data['evidence_persisted'] is False
        assert data['searched'] is True and len(calls)==1
        assert 'simulated disk failure' not in response.text

def test_agent_config_defaults_and_validation():
    from pydantic import ValidationError
    from routewise.core.config import RouteWiseSettings
    defaults=RouteWiseSettings(_env_file=None)
    assert 60<=defaults.routewise_agent_evidence_ttl_seconds<=3600
    assert 1024<=defaults.routewise_agent_evidence_max_bytes<=262144
    assert 5<=defaults.routewise_agent_search_timeout_seconds<=180
    with pytest.raises(ValidationError):
        RouteWiseSettings(_env_file=None,routewise_agent_evidence_ttl_seconds=1)
    with pytest.raises(ValidationError):
        RouteWiseSettings(_env_file=None,routewise_agent_evidence_max_bytes=500)
    with pytest.raises(ValidationError):
        RouteWiseSettings(_env_file=None,routewise_agent_search_timeout_seconds=1)


# ROUTEWISE_AGENT_C1
def test_c1_groq_classifier_validates_reference_and_schema(monkeypatch):
    import routewise.groq_intent as groq_intent
    from routewise.groq_intent import GroqMessageClassifier
    # The autouse fixture disables Groq. Override the classifier's imported
    # settings accessor locally; the transport remains a pure offline stub.
    settings=core_config.RouteWiseSettings(_env_file=None).model_copy(
        update={'routewise_groq_enabled':True})
    monkeypatch.setattr(groq_intent,'get_settings',lambda:settings)
    def fake(body):
        return {'choices':[{'message':{'content':
            '{"message_type":"EVIDENCE_QUESTION","subject":"TRAIN","reference_id":"12958","confidence":"HIGH"}'}}]}
    result=GroqMessageClassifier(request_fn=fake)('Why did you leave out train 12958?',{})
    assert result.message_type=='EVIDENCE_QUESTION'
    with pytest.raises(ValueError):
        GroqMessageClassifier(request_fn=fake)('Why did you leave out train 12916?',{})

def test_c1_graph_classified_question_no_search():
    import asyncio
    from routewise.unified_agent_workflow import run_agent
    from routewise.conversation_agents import MessageClassification
    calls=[]
    async def search(intent):calls.append(intent);return {'routes':[]}
    state=asyncio.run(run_agent('Why did you leave out train 12958?',
        {'origin':'Delhi'},execute_search=True,search=search,
        evidence={'rail_discovery':[{'kind':'TRAIN','train_number':'12958',
                                    'availability_exclusion':'WAITLIST'}]},
        classification=MessageClassification(message_type='EVIDENCE_QUESTION',
             subject='TRAIN',reference_id='12958',confidence='HIGH')))
    assert state['status']=='EVIDENCE_ANSWER' and not state['searched']
    assert 'waitlisted' in state['explanation'] and calls==[]


# ROUTEWISE_AGENT_C2
def test_c2_expanded_questions_use_only_stored_evidence():
    from routewise.conversation_agents import evidence_question, explain_evidence_question
    evidence={'routes':[{'total_fare_paise':100000,'duration_minutes':240,
                         'legs':[{'mode':'TRAIN'},{'mode':'BUS'}]},
                        {'total_fare_paise':140000,'duration_minutes':180,
                         'legs':[{'mode':'FLIGHT'}]}],
              'search_coverage':{'planned_queries':5,'attempted_queries':3,
                                 'skipped_queries':2,'failed_queries':1},
              'warnings':['QUERY_PLAN_TRUNCATED']}
    checks={
        'which was the fastest route?':'route 2',
        'how much more expensive was the second route?':'INR 400.00 more',
        'which transport modes were used in the first route?':'TRAIN -> BUS',
        'what information was missing?':'2 skipped provider queries',
    }
    for message,expected in checks.items():
        assert evidence_question(message) is not None
        assert expected in explain_evidence_question(message,evidence)

def test_c2_missing_evidence_never_invents_comparison():
    from routewise.conversation_agents import explain_evidence_question
    assert 'does not contain two priced' in explain_evidence_question(
        'how much more expensive was the second route?',{'routes':[]})
    assert 'unavailable or expired' in explain_evidence_question(
        'which was the fastest route?',None)
