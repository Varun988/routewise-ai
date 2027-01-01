"""C5.3 final offline agent HTTP acceptance. No real Groq or providers."""
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
import routewise.api.conversation_agents as api
import routewise.unified_agent_workflow as workflow
import routewise.core.config as config
from routewise.session_store import SQLiteSessions

@pytest.fixture(autouse=True)
def offline(monkeypatch):
    original=config.get_settings
    def settings():
        return original().model_copy(update={
            'routewise_langgraph_enabled':False,'routewise_groq_enabled':False,
            'routewise_groq_calls_per_turn':3})
    monkeypatch.setattr(config,'get_settings',settings)
    monkeypatch.setattr(api,'get_settings',settings)

def app_with_stub(calls, response=None):
    app=FastAPI()
    @app.post('/api/v1/search-v2')
    async def v2(intent:dict):
        calls.append(dict(intent))
        return response if response is not None else {
            'routes':[{'total_fare_paise':120000,'duration_minutes':180,
                       'legs':[{'mode':'TRAIN','service_id':'12958','origin_stop':'rail:NDLS','destination_stop':'rail:SBIB'}]}],
            'rail_discovery':[{'kind':'TRAIN','train_number':'12958','availability_exclusion':'WAITLIST'}],
            'provider_coverage':{'outcome_counts':{'FAILED':1}},'conditional_routes':[]}
    app.include_router(api.router)
    return app

def test_http_multiturn_evidence_and_refinement(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(api,'sessions',SQLiteSessions(Path(tmp)/'s.sqlite'))
        calls=[]
        client=TestClient(app_with_stub(calls))
        first=client.post('/api/v1/agent/chat',json={'message':'Bengaluru to Delhi on 2027-01-05 cheapest','execute_search':True})
        assert first.status_code==200,first.text
        body=first.json();assert body['status']=='RESULTS' and body['evidence_persisted']
        key=body['session_id']
        question=client.post('/api/v1/agent/chat',json={'session_id':key,'message':'why was train 12958 excluded?','execute_search':True})
        assert question.status_code==200,question.text
        assert question.json()['status']=='EVIDENCE_ANSWER' and not question.json()['searched']
        assert len(calls)==1
        changed=client.post('/api/v1/agent/chat',json={'session_id':key,'message':'make it fastest'})
        assert changed.status_code==200,changed.text
        assert changed.json()['intent']['priority']=='FASTEST'
        assert len(calls)==1
        # Evidence from the previous search must not be usable for the refined intent.
        current_intent=changed.json()['intent']
        assert api.sessions.read_evidence(key,current_intent) is None

def test_http_overlapping_session_updates_return_conflict(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(api,'sessions',SQLiteSessions(Path(tmp)/'s.sqlite'))
        app=app_with_stub([])
        with TestClient(app) as client:
            first=client.post('/api/v1/agent/chat',json={'message':'Bengaluru to Delhi on 2027-01-05'})
            assert first.status_code==200
            key=first.json()['session_id']
        original=workflow.run_agent
        barrier=threading.Barrier(2,timeout=10)
        async def synchronized(message,*args,**kwargs):
            await asyncio.to_thread(barrier.wait)
            return await original(message,*args,**kwargs)
        monkeypatch.setattr(workflow,'run_agent',synchronized)
        def request(message):
            with TestClient(app) as client:
                return client.post('/api/v1/agent/chat',json={'session_id':key,'message':message})
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(request,'fastest'),pool.submit(request,'cheapest')]
            responses=[f.result(timeout=20) for f in futures]
        assert sorted(r.status_code for r in responses)==[200,409]
        assert api.sessions.read_with_revision(key)[1]==2

def test_http_no_search_flag_never_invokes_provider(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(api,'sessions',SQLiteSessions(Path(tmp)/'s.sqlite'))
        calls=[]
        response=TestClient(app_with_stub(calls)).post('/api/v1/agent/chat',json={
            'message':'Bengaluru to Delhi on 2027-01-05','execute_search':False})
        assert response.status_code==200 and response.json()['status']=='READY'
        assert calls==[]

def test_http_invalid_session_rejected(monkeypatch):
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(api,'sessions',SQLiteSessions(Path(tmp)/'s.sqlite'))
        response=TestClient(app_with_stub([])).post('/api/v1/agent/chat',json={
            'session_id':'f'*32,'message':'fastest'})
        assert response.status_code==404
