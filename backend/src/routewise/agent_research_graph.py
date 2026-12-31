"""Async LangGraph V2 research orchestration.

The graph never calls provider adapters directly. The injected search callback
must use the existing guarded V2 endpoint. No LLM can alter search results.
"""
from typing import TypedDict, Any, Callable, Awaitable
from routewise.conversation_agents import explain

class ResearchState(TypedDict, total=False):
    intent: dict
    status: str
    searched: bool
    result: dict
    explanation: str
    error: str
    http_status: int


def build_research_graph(search: Callable[[dict], Awaitable[dict]]):
    from langgraph.graph import StateGraph, START, END

    async def research(s: ResearchState):
        # Only a prevalidated intent reaches this stage.
        try:
            response = await search(dict(s['intent']))
            if not isinstance(response, dict):
                return {'status': 'SEARCH_FAILED', 'searched': True,
                        'error': 'Invalid V2 search response'}
            if response.get('_routewise_search_error'):
                return {'status': 'SEARCH_FAILED', 'searched': True,
                        'http_status': response.get('http_status', 502),
                        'error': str(response.get('detail', 'V2 search failed'))[:500]}
            return {'status': 'RESULTS', 'searched': True, 'result': response}
        except Exception as exc:
            # No provider error or credentials are leaked to API clients.
            return {'status': 'SEARCH_FAILED', 'searched': True,
                    'error': 'V2 search invocation failed',
                    'http_status': 502}

    def choose(s: ResearchState):
        return 'recommend' if s.get('status') == 'RESULTS' else 'end'

    def recommend(s: ResearchState):
        # Existing deterministic result is authoritative; explain() does not
        # fabricate prices or availability.
        return {'explanation': explain(s['result'])}

    graph = StateGraph(ResearchState)
    graph.add_node('research', research)
    graph.add_node('recommend', recommend)
    graph.add_edge(START, 'research')
    graph.add_conditional_edges('research', choose,
                                {'recommend': 'recommend', 'end': END})
    graph.add_edge('recommend', END)
    return graph.compile()


async def run_research(intent: dict, search: Callable[[dict], Awaitable[dict]]):
    if not isinstance(intent, dict) or not intent.get('origin') or not intent.get('destination') or not intent.get('departure_date'):
        raise ValueError('Complete validated intent required')
    graph = build_research_graph(search)
    return await graph.ainvoke({'intent': dict(intent), 'searched': False})
