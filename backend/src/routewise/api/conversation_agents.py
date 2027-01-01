from routewise.core.config import get_settings
from routewise.c5_groq_budget import groq_turn_budget
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from routewise.conversation_agents import Sessions, interpret, explain
from routewise.agent_intent_schema import validate_intent

router=APIRouter(prefix='/api/v1/agent',tags=['conversation-agents'])
from routewise.session_store import SQLiteSessions
from routewise.core.config import get_settings
_session_settings = get_settings()
sessions = (SQLiteSessions(_session_settings.routewise_agent_session_db,
           ttl_seconds=_session_settings.routewise_agent_session_ttl_seconds)
           if _session_settings.routewise_agent_session_db else Sessions())
class Chat(BaseModel):
    message: str=Field(min_length=1,max_length=2000)
    session_id: str|None=None
    execute_search: bool=False

# ROUTEWISE_AGENT_C5_1: request-local scope; contextvars propagate into asyncio.to_thread.
@router.post('/chat')
async def chat(payload: Chat, request: Request):
    with groq_turn_budget(get_settings().routewise_groq_calls_per_turn):
        return await _chat_with_budget(payload,request)

async def _chat_with_budget(payload: Chat, request: Request):
    if payload.session_id and not sessions.exists(payload.session_id):
        raise HTTPException(404, 'Unknown session')

    from routewise.core.config import get_settings
    from routewise.unified_agent_workflow import run_agent
    from pydantic import ValidationError
    import httpx
    settings = get_settings()

    async def guarded_v2(intent):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=request.app),
                                     base_url='http://routewise.local', timeout=settings.routewise_agent_search_timeout_seconds) as client:
            response = await client.post('/api/v1/search-v2', json=intent)
        if response.status_code != 200:
            return {'_routewise_search_error':True,'http_status':response.status_code,
                    'detail':response.text[:500]}
        return response.json()

    resolver=None
    if settings.routewise_langgraph_enabled and settings.routewise_groq_enabled:
        from routewise.groq_intent import GroqIntentResolver
        resolver=GroqIntentResolver()
    def validate_locations(fields):
        cfg = getattr(request.app.state, 'routewise_v2', None)
        registry = getattr(cfg, 'registry', None)
        if registry is None:
            return fields
        for key in ('origin', 'destination'):
            name = fields.get(key)
            if not name:
                continue
            try:
                city_key = registry.city(name)
            except ValueError:
                fields.pop(key, None)
            else:
                fields[key] = next((stop.city for stop in registry.stops
                                    if stop.city.casefold() == city_key), name)
        return fields

    # ROUTEWISE_AGENT_C3: optional result-only narration.
    evidence_narrator=None
    if settings.routewise_langgraph_enabled and settings.routewise_groq_enabled:
        from routewise.groq_intent import GroqEvidenceNarrator
        evidence_narrator=GroqEvidenceNarrator()

    # ROUTEWISE_AGENT_C5_1: a request-local allowance shared by all Groq stages.
    from routewise.c5_groq_budget import groq_turn_budget

    # ROUTEWISE_EVIDENCE_B2: only SQLite-backed sessions persist evidence.
    from routewise.conversation_agents import evidence_question, deterministic_classification
    from routewise.conversation_agents import MessageClassification
    import asyncio
    # ROUTEWISE_AGENT_C5_2: optimistic revision for overlapping requests.
    if payload.session_id and hasattr(sessions,'read_with_revision'):
        previous,session_revision=sessions.read_with_revision(payload.session_id)
        if session_revision is None:raise HTTPException(404,'Unknown or expired session')
    else:
        previous=sessions.read(payload.session_id)
        session_revision=None
    classification=deterministic_classification(payload.message,previous)
    # ROUTEWISE_AGENT_C1: fail closed to deterministic classification on LLM errors.
    if not evidence_question(payload.message) and settings.routewise_langgraph_enabled and settings.routewise_groq_enabled:
        try:
            from routewise.groq_intent import GroqMessageClassifier
            candidate=await asyncio.to_thread(GroqMessageClassifier(),payload.message,previous)
            if candidate.confidence=='HIGH':
                classification=candidate
        except Exception:
            pass
    stored_evidence=None
    if classification.message_type=='EVIDENCE_QUESTION' and payload.session_id and hasattr(sessions,'read_evidence'):
        stored_evidence=sessions.read_evidence(payload.session_id,previous)

    try:
        state=await run_agent(payload.message,previous,
                              execute_search=payload.execute_search,
                              search=guarded_v2 if payload.execute_search else None,
                              intent_resolver=resolver,
                              location_validator=validate_locations, evidence=stored_evidence, classification=classification,
                              evidence_narrator=evidence_narrator)
    except (ValueError,TypeError,ValidationError) as exc:
        raise HTTPException(422,str(exc)) from exc

    try:
        if payload.session_id and session_revision is not None:
            key=sessions.save(payload.session_id,state['intent'],expected_revision=session_revision)
        else:
            key=sessions.save(payload.session_id,state['intent'])
    except Exception as exc:
        from routewise.session_store import SessionConflict
        if isinstance(exc,SessionConflict):
            raise HTTPException(409,'Session changed during request; retry with current session') from None
        raise
    # ROUTEWISE_AGENT_CONFIG_RELIABILITY: search success must not depend on optional evidence writes.
    evidence_persisted=False
    if state['status']=='RESULTS' and hasattr(sessions,'save_evidence'):
        try:
            sessions.save_evidence(key,state['intent'],state['result'],
                ttl_seconds=settings.routewise_agent_evidence_ttl_seconds,
                max_bytes=settings.routewise_agent_evidence_max_bytes)
            evidence_persisted=True
        except Exception as exc:
            import logging
            # Only exception type, never raw SQL, paths, provider data, or credentials.
            logging.getLogger(__name__).warning('Agent evidence persistence unavailable (%s)',type(exc).__name__)
    response={'session_id':key,'status':state['status'],
              'intent':state['intent'],'searched':state.get('searched',False),
              'intent_source':state.get('intent_source','DETERMINISTIC')}
    if state.get('missing'):
        response['missing']=state['missing']
    if state['status'] in ('READY','NEEDS_INPUT','EVIDENCE_ANSWER','EVIDENCE_UNAVAILABLE'):
        response['explanation']=state.get('explanation','')
    if state['status']=='RESULTS':
        response['evidence_persisted']=evidence_persisted
        response['result']=state['result']
        response['explanation']=state['explanation']
    elif state['status']=='SEARCH_FAILED':
        response['http_status']=state.get('http_status',502)
        response['detail']=state.get('error','V2 search failed')
    return response

def resolve_chat_intent(message, previous):
    """Opt-in LangGraph intent stage with deterministic fail-closed fallback.

    No graph research callback is provided and execute_search is always False.
    """
    import os
    if not get_settings().routewise_langgraph_enabled:
        return interpret(message, previous)
    state = {'message': message, 'previous_intent': previous or {}, 'execute_search': False}
    try:
        from routewise.langgraph_workflow import build_graph
        resolver = None
        if get_settings().routewise_groq_enabled:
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
