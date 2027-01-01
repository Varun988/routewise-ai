"""C5.1 offline call budget tests."""
import asyncio
import pytest
from routewise.c5_groq_budget import groq_turn_budget,consume_groq_call,GroqBudgetExceeded

def test_exhaustion_and_reset():
    with groq_turn_budget(2):
        consume_groq_call();consume_groq_call()
        with pytest.raises(GroqBudgetExceeded):consume_groq_call()
    with groq_turn_budget(1):consume_groq_call()

@pytest.mark.parametrize('limit',[0,4,True,-1])
def test_bad_limits(limit):
    with pytest.raises(ValueError):
        with groq_turn_budget(limit):pass

def test_async_task_isolation():
    async def task():
        with groq_turn_budget(1):
            await asyncio.to_thread(consume_groq_call)
            with pytest.raises(GroqBudgetExceeded):
                await asyncio.to_thread(consume_groq_call)
    async def run():
        await asyncio.gather(task(),task())
    asyncio.run(run())

def test_transport_consumes_before_sdk_call(monkeypatch):
    import sys
    from types import SimpleNamespace
    import routewise.groq_intent as m
    calls=[]
    class FakeGroq:
        def __init__(self,**kwargs):
            self.chat=SimpleNamespace(completions=SimpleNamespace(create=self.create))
        def create(self,**kwargs):
            calls.append(1)
            return SimpleNamespace(model_dump=lambda mode:{'choices':[{'message':{'content':'{}'}}]})
    monkeypatch.setattr(m,'get_settings',lambda:SimpleNamespace(groq_api_key=SimpleNamespace(get_secret_value=lambda:'offline'),routewise_groq_timeout_seconds=20))
    monkeypatch.setitem(sys.modules,'groq',SimpleNamespace(Groq=FakeGroq))
    with groq_turn_budget(1):
        m.GroqIntentResolver._post({'model':'offline','messages':[]})
        with pytest.raises(GroqBudgetExceeded):m.GroqIntentResolver._post({'model':'offline','messages':[]})
    assert len(calls)==1
