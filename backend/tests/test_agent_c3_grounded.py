"""C3 offline regression tests."""
import asyncio
import pytest
from routewise.c3_grounding import result_facts,grounded_result_explanation
from routewise.unified_agent_workflow import run_agent

RESULT={'routes':[{'total_fare_paise':125000,'duration_minutes':450}], 'conditional_routes':[]}

def test_fact_values():
    facts=result_facts(RESULT)
    assert facts['F2']=='Route 1 has a listed fare of INR 1,250.00.'
    assert facts['F3']=='Route 1 has a listed duration of 7h 30m.'

def test_grounded_selection():
    text=grounded_result_explanation('summarize',RESULT,lambda m,f:['F2'])
    assert 'INR 1,250.00' in text and 'not guaranteed' in text

@pytest.mark.parametrize('ids',[[],['F99'],['F2','F2'],['F2',3]])
def test_invalid_ids_rejected(ids):
    with pytest.raises((ValueError,TypeError)):
        grounded_result_explanation('summarize',RESULT,lambda m,f:ids)

def test_graph_narration_and_fallback():
    calls=[]
    async def search(intent):
        calls.append(intent)
        return RESULT
    async def run(narrator):
        return await run_agent('Bangalore to Delhi on 2027-01-05 cheapest',execute_search=True,search=search,evidence_narrator=narrator)
    good=asyncio.run(run(lambda m,f:['F2']))
    assert good['status']=='RESULTS' and 'INR 1,250.00' in good['explanation']
    bad=asyncio.run(run(lambda m,f:['F999']))
    assert bad['status']=='RESULTS' and 'First listed fare' in bad['explanation']
    assert len(calls)==2

def test_followup_never_searches_or_narrates():
    async def forbidden(intent):raise AssertionError('Search invoked')
    def forbidden_narrator(message,facts):raise AssertionError('Narrator invoked')
    state=asyncio.run(run_agent('which was the cheapest route?',execute_search=True,search=forbidden,evidence=RESULT,evidence_narrator=forbidden_narrator))
    assert state['status']=='EVIDENCE_ANSWER' and not state['searched']
