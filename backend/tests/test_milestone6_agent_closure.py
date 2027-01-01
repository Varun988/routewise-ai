import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
import routewise.api.conversation_agents as agent_api
import routewise.core.config as core_config
from routewise.session_store import SQLiteSessions
from routewise.unified_agent_workflow import run_agent
from routewise.conversation_agents import explain
from routewise.location_registry import Stop, LocationRegistry


def registry():
    return LocationRegistry('agent-test', [
        Stop('rail:JP','Jaipur','TRAIN','JP','Jaipur Junction'),
        Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi')],
        aliases={'pink city':'Jaipur'})


def test_location_callback_clarifies_without_search():
    calls=[]
    async def search(intent):
        calls.append(intent)
        return {'routes':[]}
    def validate(fields):
        reg=registry()
        for key in ('origin','destination'):
            if fields.get(key):
                try: reg.city(fields[key])
                except ValueError: fields.pop(key,None)
        return fields
    state=asyncio.run(run_agent('Bangalore to Delhi on 2027-01-05',
                                 search=search,execute_search=True,location_validator=validate))
    assert state['status']=='NEEDS_INPUT' and state['missing']==['origin']
    assert calls==[]


def test_http_configured_registry_clarifies_before_search(monkeypatch):
    original=core_config.get_settings
    monkeypatch.setattr(core_config,'get_settings',lambda:original().model_copy(
        update={'routewise_groq_enabled':False,'routewise_langgraph_enabled':False}))
    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(agent_api,'sessions',SQLiteSessions(Path(tmp)/'sessions.sqlite',ttl_seconds=604800))
        app=FastAPI()
        class Config:
            def __init__(self): self.registry=registry()
        app.state.routewise_v2=Config()
        calls=[]
        @app.post('/api/v1/search-v2')
        def stub(intent:dict):
            calls.append(intent)
            return {'routes':[],'conditional_routes':[]}
        app.include_router(agent_api.router)
        response=TestClient(app).post('/api/v1/agent/chat',json={
            'message':'Bangalore to Delhi on 2027-01-05','execute_search':True})
        assert response.status_code==200,response.text
        body=response.json()
        assert body['status']=='NEEDS_INPUT' and body['missing']==['origin']
        assert calls==[]


def test_recommendation_uses_only_v2_comparison_numbers():
    text=explain({'routes':[
        {'total_fare_paise':100000,'total_duration_minutes':180,
         'local_transfers':[{'origin_stop':'a','destination_stop':'b'}]},
        {'total_fare_paise':150000,'total_duration_minutes':120}],
        'conditional_routes':[]})
    assert 'INR 500.00 more' in text
    assert '60 minutes' in text
    assert '1 documented local transfer' in text
    assert 'booking are not guaranteed' in text
