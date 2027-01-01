import asyncio,json,pytest
from routewise.conversation_agents import interpret
from routewise.groq_intent import GroqIntentResolver
from routewise.unified_agent_workflow import run_agent

def test_budget_and_mode_exclusion():
    f,missing=interpret('Bangalore to Delhi on 2027-01-05 only trains and flights under Rs 3000')
    assert not missing and f['max_fare_paise']==300000
    assert f['allowed_modes']==['TRAIN','FLIGHT']

def test_clear_budget_and_followup():
    old,_=interpret('Bangalore to Delhi on 2027-01-05 under Rs 3000')
    f,missing=interpret('forget the budget, fastest, no buses',old)
    assert not missing and 'max_fare_paise' not in f and f['priority']=='FASTEST'
    assert 'BUS' not in f['allowed_modes']

def test_no_modes_fails():
    with pytest.raises(ValueError): interpret('no trains no buses no flights')

def test_groq_unlisted_location(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_GROQ_ENABLED','1')
    fake=lambda body:{'choices':[{'message':{'content':json.dumps({'origin':'Jaipur','destination':'Kochi','departure_date':'2027-01-05'})}}]}
    f,missing=GroqIntentResolver(request_fn=fake)('journey')
    assert not missing and f['origin']=='Jaipur' and f['destination']=='Kochi'

def test_bad_groq_type_rejected(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_GROQ_ENABLED','1')
    fake=lambda body:{'choices':[{'message':{'content':'{"max_fare_paise":"cheap"}'}}]}
    with pytest.raises((ValueError,TypeError)):
        GroqIntentResolver(request_fn=fake)('hello')

def test_four_responsibilities_offline():
    calls=[]
    async def search(intent):
        calls.append(intent)
        return {'routes':[{'total_fare_paise':123400,'total_duration_minutes':180,'legs':[{'mode':'TRAIN'}]}],'conditional_routes':[]}
    s=asyncio.run(run_agent('Bangalore to Delhi on 2027-01-05 only trains',search=search,execute_search=True))
    assert s['status']=='RESULTS' and len(calls)==1
    assert calls[0]['allowed_modes']==['TRAIN']
    assert '1,234.00' in s['explanation'] and '3h 0m' in s['explanation']
