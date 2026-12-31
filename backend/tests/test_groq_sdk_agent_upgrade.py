import json
from types import SimpleNamespace
from routewise.groq_intent import GroqIntentResolver
from routewise.api.conversation_agents import resolve_chat_intent


def test_sdk_transport_uses_official_client(monkeypatch):
    import sys
    called = {}
    class FakeCompletion:
        def create(self, **kwargs):
            called.update(kwargs)
            return SimpleNamespace(model_dump=lambda mode: {
                'choices': [{'message': {'content': '{}'}}]})
    class FakeGroq:
        def __init__(self, **kwargs):
            assert kwargs['max_retries'] == 0
            assert kwargs['timeout'] == 20
            assert kwargs['api_key'] == 'offline-key'
            self.chat = SimpleNamespace(completions=FakeCompletion())
    monkeypatch.setenv('GROQ_API_KEY', 'offline-key')
    monkeypatch.setitem(sys.modules, 'groq', SimpleNamespace(Groq=FakeGroq))
    result = GroqIntentResolver._post({'model': 'openai/gpt-oss-120b', 'messages': []})
    assert called['model'] == 'openai/gpt-oss-120b'
    assert result['choices'][0]['message']['content'] == '{}'


def test_default_chat_is_deterministic(monkeypatch):
    monkeypatch.delenv('ROUTEWISE_LANGGRAPH_ENABLED', raising=False)
    fields, missing = resolve_chat_intent('Bangalore to Delhi on 2027-01-05 cheapest', {})
    assert not missing and fields['origin'] == 'Bengaluru'


def test_graph_uses_offline_resolver_without_search(monkeypatch):
    import routewise.langgraph_workflow as workflow
    monkeypatch.setenv('ROUTEWISE_LANGGRAPH_ENABLED', '1')
    monkeypatch.delenv('ROUTEWISE_GROQ_ENABLED', raising=False)
    original = workflow.build_graph
    def checked(*args, **kwargs):
        assert kwargs.get('intent_resolver') is None
        graph = original(*args, **kwargs)
        class Wrapper:
            def invoke(self, state):
                assert state['execute_search'] is False
                return graph.invoke(state)
        return Wrapper()
    monkeypatch.setattr(workflow, 'build_graph', checked)
    fields, missing = resolve_chat_intent('Bangalore to Delhi on 2027-01-05 fastest', {})
    assert not missing and fields['priority'] == 'FASTEST'


def test_graph_failure_falls_back(monkeypatch):
    import routewise.langgraph_workflow as workflow
    monkeypatch.setenv('ROUTEWISE_LANGGRAPH_ENABLED', '1')
    monkeypatch.delenv('ROUTEWISE_GROQ_ENABLED', raising=False)
    monkeypatch.setattr(workflow, 'build_graph', lambda **kw: (_ for _ in ()).throw(RuntimeError('offline failure')))
    fields, missing = resolve_chat_intent('Bangalore to Delhi on 2027-01-05 cheapest', {})
    assert not missing and fields['origin'] == 'Bengaluru'
