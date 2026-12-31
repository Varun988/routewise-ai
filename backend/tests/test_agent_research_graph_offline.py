import asyncio
import pytest
from routewise.agent_research_graph import run_research


async def _research_calls_guarded_v2_once():
    calls = []
    async def fake_v2(intent):
        calls.append(intent)
        return {'routes': [], 'coverage': {'planned_queries': 0}}
    intent = {'origin': 'Bengaluru', 'destination': 'Delhi',
              'departure_date': '2027-01-05', 'allowed_modes': ['TRAIN', 'BUS', 'FLIGHT']}
    result = await run_research(intent, fake_v2)
    assert len(calls) == 1 and calls[0] == intent
    assert result['status'] == 'RESULTS' and result['searched'] is True
    assert result['result']['routes'] == []


async def _v2_failure_does_not_recommend():
    async def fake_v2(intent):
        return {'_routewise_search_error': True, 'http_status': 429,
                'detail': 'Provider budget reached'}
    result = await run_research({'origin': 'Bengaluru', 'destination': 'Delhi',
                                 'departure_date': '2027-01-05'}, fake_v2)
    assert result['status'] == 'SEARCH_FAILED'
    assert result['http_status'] == 429
    assert 'result' not in result


async def _v2_exception_is_bounded():
    async def fake_v2(intent):
        raise RuntimeError('sensitive provider exception')
    result = await run_research({'origin': 'Bengaluru', 'destination': 'Delhi',
                                 'departure_date': '2027-01-05'}, fake_v2)
    assert result['status'] == 'SEARCH_FAILED'
    assert 'sensitive' not in result['error']


async def _missing_intent_rejected_without_provider_call():
    calls = []
    async def fake_v2(intent):
        calls.append(intent)
        return {}
    with pytest.raises(ValueError):
        await run_research({'origin': 'Bengaluru'}, fake_v2)
    assert not calls


def test_research_calls_guarded_v2_once():
    asyncio.run(_research_calls_guarded_v2_once())

def test_v2_failure_does_not_recommend():
    asyncio.run(_v2_failure_does_not_recommend())

def test_v2_exception_is_bounded():
    asyncio.run(_v2_exception_is_bounded())

def test_missing_intent_rejected_without_provider_call():
    asyncio.run(_missing_intent_rejected_without_provider_call())
