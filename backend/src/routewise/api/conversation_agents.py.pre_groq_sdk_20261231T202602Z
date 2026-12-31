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
    try: fields,missing=interpret(payload.message,sessions.read(payload.session_id))
    except (ValueError,TypeError) as exc: raise HTTPException(422,str(exc)) from exc
    key=sessions.save(payload.session_id,fields)
    if missing:
        return {'session_id':key,'status':'NEEDS_INPUT','missing':missing,'intent':fields,'searched':False}
    if not payload.execute_search:
        return {'session_id':key,'status':'READY','intent':fields,'searched':False}
    # Research orchestrator delegates to the existing V2 endpoint and safeguards.
    import httpx
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=request.app),base_url='http://routewise.local',timeout=120) as client:
        response=await client.post('/api/v1/search-v2',json=fields)
    if response.status_code!=200:
        return {'session_id':key,'status':'SEARCH_FAILED','http_status':response.status_code,'detail':response.text[:500]}
    result=response.json()
    return {'session_id':key,'status':'RESULTS','intent':fields,'explanation':explain(result),'result':result,'searched':True}
