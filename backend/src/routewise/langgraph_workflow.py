"""LangGraph orchestration for RouteWise. Optional dependency: langgraph.
No provider calls without explicit opt-in and injected search callback.
"""
from typing import TypedDict, Any, Callable
from routewise.conversation_agents import interpret, explain

class TravelState(TypedDict, total=False):
    message: str
    previous_intent: dict
    intent: dict
    missing: list
    execute_search: bool
    searched: bool
    status: str
    result: dict
    explanation: str
    error: str

def build_graph(search: Callable[[dict],dict] | None = None, intent_resolver=None):
    try:
        from langgraph.graph import StateGraph, START, END
    except ImportError as exc:
        raise RuntimeError('Install compatible langgraph package to enable graph workflow') from exc
    def intent_node(s:TravelState):
        intent,missing=(intent_resolver(s['message'],s.get('previous_intent')) if intent_resolver else interpret(s['message'],s.get('previous_intent')))
        return {'intent':intent,'missing':missing,'searched':False}
    def choose(s:TravelState):
        if s.get('missing'): return 'clarify'
        if not s.get('execute_search'): return 'ready'
        return 'research'
    def clarify(s:TravelState):
        return {'status':'NEEDS_INPUT','explanation':'Please provide: '+', '.join(s['missing'])}
    def ready(s:TravelState):
        return {'status':'READY','explanation':'Intent prepared. Search not executed.'}
    def research(s:TravelState):
        if search is None:
            return {'status':'SEARCH_NOT_CONFIGURED','searched':False,'error':'No guarded V2 search callback configured'}
        result=search(dict(s['intent']))
        if not isinstance(result,dict):
            return {'status':'SEARCH_FAILED','searched':True,'error':'Invalid search response'}
        return {'status':'RESULTS','searched':True,'result':result}
    def recommendation(s:TravelState):
        return {'explanation':explain(s['result'])}
    g=StateGraph(TravelState)
    for name,fn in [('intent',intent_node),('clarify',clarify),('ready',ready),('research',research),('recommendation',recommendation)]:
        g.add_node(name,fn)
    g.add_edge(START,'intent')
    g.add_conditional_edges('intent',choose,{'clarify':'clarify','ready':'ready','research':'research'})
    g.add_edge('clarify',END);g.add_edge('ready',END)
    g.add_conditional_edges('research',lambda s:'recommendation' if s.get('status')=='RESULTS' else 'end',{'recommendation':'recommendation','end':END})
    g.add_edge('recommendation',END)
    return g.compile()
