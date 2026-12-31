from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from routewise.conversation_agents import Sessions, interpret, explain

router=APIRouter(prefix='/api/v1/agent',tags=['conversation-agents'])
sessions=Sessions()
class Chat(BaseModel):
    message: str=Field(min_length=1,max_length=2000)
    session_id: str|None=None
    execute_search: bool=False

@router.post('/chat')
async def chat(payload:Chat, request:Request):
    if payload.session_id and payload.session_id not in sessions.data:
        raise HTTPException(404,'Unknown session')
    try: fields,missing=resolve_chat_intent(payload.message,sessions.read(payload.session_id))
    except (ValueError,TypeError) as exc: raise HTTPException(422,str(exc)) from exc
    key=sessions.save(payload.session_id,fields)
    if missing:
        return {'session_id':key,'status':'NEEDS_INPUT','missing':missing,'intent':fields,'searched':False}
    if not payload.execute_search:
        return {'session_id':key,'status':'READY','intent':fields,'searched':False}
    # Both paths delegate exclusively to the existing guarded V2 API.
    import os
    import httpx
    async def guarded_v2(intent):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=request.app),
                                     base_url='http://routewise.local', timeout=120) as client:
            response = await client.post('/api/v1/search-v2', json=intent)
        if response.status_code != 200:
            return {'_routewise_search_error': True,
                    'http_status': response.status_code,
                    'detail': response.text[:500]}
        return response.json()

    if os.getenv('ROUTEWISE_AGENT_RESEARCH_GRAPH_ENABLED') == '1':
        from routewise.agent_research_graph import run_research
        state = await run_research(fields, guarded_v2)
        if state['status'] != 'RESULTS':
            return {'session_id': key, 'status': 'SEARCH_FAILED',
                    'http_status': state.get('http_status', 502),
                    'detail': state.get('error', 'V2 search failed'),
                    'searched': state.get('searched', False)}
        return {'session_id': key, 'status': 'RESULTS', 'intent': fields,
                'explanation': state['explanation'], 'result': state['result'],
                'searched': True}

    # Backward-compatible behavior when the research graph flag is disabled.
    result = await guarded_v2(fields)
    if isinstance(result, dict) and result.get('_routewise_search_error'):
        return {'session_id': key, 'status': 'SEARCH_FAILED',
                'http_status': result['http_status'], 'detail': result['detail']}
    return {'session_id': key, 'status': 'RESULTS', 'intent': fields,
            'explanation': explain(result), 'result': result, 'searched': True}


def resolve_chat_intent(message, previous):
    """Opt-in LangGraph intent stage with deterministic fail-closed fallback.

    No graph research callback is provided and execute_search is always False.
    """
    import os
    if os.getenv('ROUTEWISE_LANGGRAPH_ENABLED') != '1':
        return interpret(message, previous)
    state = {'message': message, 'previous_intent': previous or {}, 'execute_search': False}
    try:
        from routewise.langgraph_workflow import build_graph
        resolver = None
        if os.getenv('ROUTEWISE_GROQ_ENABLED') == '1':
            from routewise.groq_intent import GroqIntentResolver
            resolver = GroqIntentResolver()
        result = build_graph(intent_resolver=resolver).invoke(state)
        fields, missing = result['intent'], result['missing']
        # Validate the final graph output via the existing deterministic parser.
        return interpret(message, fields)
    except Exception:
        # Model, schema, or graph failure falls back. Invalid user input
        # still raises from interpret() and becomes HTTP 422.
        return interpret(message, previous)
