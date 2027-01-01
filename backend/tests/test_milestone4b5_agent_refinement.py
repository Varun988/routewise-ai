"""Offline agent refinement and delegated inventory reuse reporting."""
import asyncio
from routewise.conversation_agents import interpret, explain
from routewise.agent_intent_schema import validate_intent
from routewise.unified_agent_workflow import run_agent


def _initial():
    fields, missing = interpret('Bengaluru to Delhi on 2027-01-05 cheapest')
    fields, missing = validate_intent(fields, missing)
    assert missing == []
    return fields


def test_fastest_followup_preserves_journey():
    before = _initial()
    after, missing = validate_intent(*interpret('Actually make it fastest', before))
    assert not missing
    assert after['priority'] == 'FASTEST'
    for field in ('origin', 'destination', 'departure_date', 'allowed_modes',
                  'allow_rac', 'allow_unknown_availability'):
        assert after[field] == before[field]


def test_date_change_is_not_reused_as_original_intent():
    before = _initial()
    after, missing = validate_intent(*interpret('2027-01-06 fastest', before))
    assert not missing
    assert after['departure_date'] == '2027-01-06'
    assert after['priority'] == 'FASTEST'


def test_unified_graph_delegates_each_refinement_to_v2():
    async def scenario():
        calls = []
        async def search(intent):
            calls.append(dict(intent))
            return {'routes': [], 'conditional_routes': [],
                    'search_coverage': {'cached_provider_queries': 1,
                                        'planned_queries': 2}}
        first = await run_agent('Bengaluru to Delhi on 2027-01-05 cheapest',
                                execute_search=True, search=search)
        second = await run_agent('Actually make it fastest', first['intent'],
                                 execute_search=True, search=search)
        assert first['status'] == second['status'] == 'RESULTS'
        assert first['intent']['priority'] == 'CHEAPEST'
        assert second['intent']['priority'] == 'FASTEST'
        assert len(calls) == 2
        assert calls[0]['departure_date'] == calls[1]['departure_date']
        assert '1 provider query result(s) reused' in second['explanation']
    asyncio.run(scenario())


def test_explanation_does_not_claim_verification_from_cache():
    message = explain({'routes': [], 'conditional_routes': [],
                       'search_coverage': {'cached_provider_queries': 2,
                                           'planned_queries': 3}})
    assert '2 provider query result(s) reused' in message
    assert 'Availability and booking are not guaranteed' in message
    assert 'Global optimality is not guaranteed' in message


def test_malformed_coverage_is_not_reported_as_reuse():
    message = explain({'routes': [], 'conditional_routes': [],
                       'search_coverage': {'cached_provider_queries': 'unknown'}})
    assert 'reused from cache' not in message
