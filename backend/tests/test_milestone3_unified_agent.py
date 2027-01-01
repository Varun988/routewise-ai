import asyncio
from routewise.unified_agent_workflow import run_agent

def run(coro): return asyncio.run(coro)

def test_clarify_no_search():
    calls=[]
    async def search(intent):calls.append(intent);return {}
    state=run(run_agent('hello',search=search,execute_search=True))
    assert state['status']=='NEEDS_INPUT' and not calls

def test_ready_no_search():
    calls=[]
    async def search(intent):calls.append(intent);return {}
    state=run(run_agent('Bangalore to Delhi on 2027-01-05',search=search))
    assert state['status']=='READY' and state['searched'] is False and not calls

def test_search_once():
    calls=[]
    async def search(intent):
        calls.append(intent)
        return {'routes':[],'conditional_routes':[]}
    state=run(run_agent('Bangalore to Delhi on 2027-01-05',
        search=search,execute_search=True))
    assert state['status']=='RESULTS' and len(calls)==1
    assert state['result']['routes']==[]

def test_search_error():
    async def search(intent):return {'_routewise_search_error':True,'http_status':503,'detail':'unavailable'}
    state=run(run_agent('Bangalore to Delhi on 2027-01-05',search=search,execute_search=True))
    assert state['status']=='SEARCH_FAILED' and state['http_status']==503

def test_sync_resolver_offloaded_and_validated():
    def resolver(message, previous):
        return ({'origin':'Bengaluru','destination':'Delhi','departure_date':'2027-01-05'},[])
    state=run(run_agent('journey please',intent_resolver=resolver))
    assert state['status']=='READY' and state['intent_source']=='LLM'

def test_invalid_model_fallback():
    def resolver(message, previous):return ({'max_transfers':9},[])
    state=run(run_agent('Bangalore to Delhi on 2027-01-05',intent_resolver=resolver))
    assert state['status']=='READY' and state['intent_source']=='DETERMINISTIC_FALLBACK'
