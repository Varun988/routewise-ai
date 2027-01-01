import asyncio
import pytest
from routewise.conversation_agents import interpret
from routewise.unified_agent_workflow import run_agent

@pytest.mark.parametrize('text,expected', [
 ('Bengaluru to Delhi on 20 January 2027, cheapest, only trains and flights','2027-01-20'),
 ('21 january 2027','2027-01-21'),('21 Jan 2027','2027-01-21'),
 ('21st Jan 2027','2027-01-21'),('January 20, 2027','2027-01-20'),
 ('Jan 20 2027','2027-01-20'),('2027-01-20','2027-01-20')])
def test_dates(text,expected):
    fields,_ = interpret(text)
    assert fields['departure_date'] == expected

def test_refinement():
    first,missing = interpret('Bengaluru to Delhi on 20 January 2027, cheapest, only trains and flights')
    assert not missing and first['allowed_modes'] == ['TRAIN','FLIGHT']
    second,missing = interpret('21 january 2027',first)
    assert not missing and second['departure_date'] == '2027-01-21'
    assert second['origin'] == 'Bengaluru' and second['destination'] == 'Delhi'
    assert second['allowed_modes'] == ['TRAIN','FLIGHT']
    third,missing = interpret('make it fastest',second)
    assert not missing and third['priority'] == 'FASTEST' and third['departure_date'] == '2027-01-21'

@pytest.mark.parametrize('text',['31 February 2027','February 30, 2027'])
def test_invalid(text):
    with pytest.raises(ValueError,match='Invalid date'):
        interpret(text)

def test_graph_offline():
    async def check():
        first=await run_agent('Bengaluru to Delhi on 20 January 2027, only trains and flights',execute_search=False)
        assert first['status']=='READY' and first['searched'] is False
        second=await run_agent('change to 21 January 2027',first['intent'],execute_search=False)
        assert second['status']=='READY' and second['searched'] is False
        assert second['intent']['departure_date']=='2027-01-21'
        assert second['intent']['allowed_modes']==['TRAIN','FLIGHT']
    asyncio.run(check())
