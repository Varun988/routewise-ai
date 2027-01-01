"""Unified async conversational workflow; V2 remains authoritative."""
import asyncio
from typing import TypedDict, Callable, Awaitable
from langgraph.graph import StateGraph, START, END
from pydantic import ValidationError
from routewise.conversation_agents import interpret, explain, evidence_question, explain_evidence_question, evidence_message_for_classification
from routewise.agent_intent_schema import validate_intent
from routewise.c3_grounding import grounded_result_explanation

class AgentState(TypedDict, total=False):
    message: str
    previous_intent: dict
    execute_search: bool
    intent: dict
    missing: list[str]
    status: str
    searched: bool
    result: dict
    explanation: str
    error: str
    http_status: int
    intent_source: str
    evidence: dict
    classification: object


def build_unified_graph(*, search: Callable[[dict], Awaitable[dict]] | None = None,
                        intent_resolver=None, location_validator=None, evidence_narrator=None):
    async def intent_node(s: AgentState):
        source='DETERMINISTIC'
        try:
            if intent_resolver is not None:
                # Groq SDK resolver is synchronous; do not block the event loop.
                fields, missing = await asyncio.to_thread(intent_resolver,
                    s['message'], s.get('previous_intent') or {})
                source='LLM'
            else:
                fields, missing = interpret(s['message'], s.get('previous_intent'))
            fields, missing = validate_intent(fields, missing)
        except (ValueError, TypeError, ValidationError):
            # Invalid model output falls back to deterministic interpretation.
            # Invalid user input still raises to the API for HTTP 422.
            if intent_resolver is None:
                raise
            fields, missing = validate_intent(*interpret(s['message'],s.get('previous_intent')))
            source='DETERMINISTIC_FALLBACK'
        except Exception:
            fields, missing = validate_intent(*interpret(s['message'],s.get('previous_intent')))
            source='DETERMINISTIC_FALLBACK'
        if not missing and location_validator is not None:
            fields, missing = validate_intent(location_validator(dict(fields)))
        return {'intent':fields,'missing':missing,'searched':False,'intent_source':source}

    def choose(s: AgentState):
        if s.get('missing'): return 'clarify'
        return 'planning' if s.get('execute_search') else 'ready'

    def clarify(s: AgentState):
        return {'status':'NEEDS_INPUT','searched':False,
                'explanation':'Please provide: '+', '.join(s['missing'])}

    def ready(s: AgentState):
        return {'status':'READY','searched':False,
                'explanation':'Intent prepared. Search not executed.'}

    def planning(s: AgentState):
        """Planning-agent handoff: validate intent, delegate actual graph planning to V2.

        This node does NOT invent topology, routes, inventory or fares.
        """
        fields, missing = validate_intent(s['intent'])
        if missing:
            return {'status': 'NEEDS_INPUT', 'missing': missing, 'searched': False}
        return {'intent': fields, 'status': 'PLANNED'}

    async def research(s: AgentState):
        if search is None:
            return {'status':'SEARCH_FAILED','searched':False,
                    'http_status':503,'error':'Guarded V2 search is not configured'}
        try:
            response=await search(dict(s['intent']))
            if not isinstance(response,dict):
                return {'status':'SEARCH_FAILED','searched':True,
                        'http_status':502,'error':'Invalid V2 search response'}
            if response.get('_routewise_search_error'):
                return {'status':'SEARCH_FAILED','searched':True,
                        'http_status':response.get('http_status',502),
                        'error':str(response.get('detail','V2 search failed'))[:500]}
            return {'status':'RESULTS','searched':True,'result':response}
        except Exception:
            return {'status':'SEARCH_FAILED','searched':True,
                    'http_status':502,'error':'V2 search invocation failed'}

    async def recommend(s: AgentState):
        # ROUTEWISE_AGENT_C3: fallback preserves existing explanation.
        if evidence_narrator is not None:
            try:
                text=await asyncio.to_thread(grounded_result_explanation,s['message'],s['result'],evidence_narrator)
                return {'explanation':text}
            except Exception:
                pass
        return {'explanation':explain(s['result'])}

    # ROUTEWISE_EVIDENCE_B2
    def evidence_node(s: AgentState):
        evidence=s.get('evidence')
        classification=s.get('classification')
        effective=evidence_message_for_classification(s['message'],classification) if classification else s['message']
        return {'status':'EVIDENCE_ANSWER' if isinstance(evidence,dict) else 'EVIDENCE_UNAVAILABLE',
                'intent':dict(s.get('previous_intent') or {}),
                'searched':False,'intent_source':'STORED_EVIDENCE',
                'explanation':explain_evidence_question(effective,evidence) if effective else 'The stored evidence cannot identify the requested item. Please provide a train number or a more specific result question.'}

    g=StateGraph(AgentState)
    for name,fn in [('intent',intent_node),('clarify',clarify),('ready',ready),
                    ('planning',planning),('research',research),('recommend',recommend)]:
        g.add_node(name,fn)
    def message_clarify(s: AgentState):
        return {'status':'NEEDS_INPUT','intent':dict(s.get('previous_intent') or {}),
                'searched':False,'intent_source':'MESSAGE_CLASSIFICATION',
                'explanation':'Please clarify whether you want a new journey search, a refinement, or a question about previous results.'}
    g.add_node('message_clarify',message_clarify)
    g.add_edge('message_clarify',END)
    g.add_node('evidence',evidence_node)
    # ROUTEWISE_AGENT_C1: one classification decision shared with the HTTP layer.
    g.add_conditional_edges(START,lambda s:(
        'evidence' if (getattr(s.get('classification'),'message_type',None)=='EVIDENCE_QUESTION' or evidence_question(s['message']))
        else 'message_clarify' if getattr(s.get('classification'),'message_type',None) in ('UNKNOWN','CLARIFICATION')
        else 'intent'),
        {'evidence':'evidence','message_clarify':'message_clarify','intent':'intent'})
    g.add_edge('evidence',END)
    g.add_conditional_edges('intent',choose,
        {'clarify':'clarify','ready':'ready','planning':'planning'})
    g.add_conditional_edges('planning',
        lambda s: 'research' if s.get('status') == 'PLANNED' else 'end',
        {'research':'research','end':END})
    g.add_edge('clarify',END)
    g.add_edge('ready',END)
    g.add_conditional_edges('research',
        lambda s:'recommend' if s.get('status')=='RESULTS' else 'end',
        {'recommend':'recommend','end':END})
    g.add_edge('recommend',END)
    return g.compile()

async def run_agent(message, previous=None, *, execute_search=False,
                    search=None, intent_resolver=None, location_validator=None, evidence=None, classification=None, evidence_narrator=None):
    graph=build_unified_graph(search=search,intent_resolver=intent_resolver,
                              location_validator=location_validator,evidence_narrator=evidence_narrator)
    return await graph.ainvoke({'message':message,'previous_intent':previous or {},
                                'execute_search':execute_search,'evidence':evidence,'classification':classification})
