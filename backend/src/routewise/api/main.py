from datetime import date
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from routewise.fixtures import fixtures
from routewise.planner import rank

app = FastAPI(title="RouteWise AI", version="0.4.0")
class SearchRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=8)
    destination: str = Field(min_length=2, max_length=8)
    departure_date: date
    allow_rac: bool = False
    max_api_calls: int = Field(default=25, ge=0, le=100)
    candidate_limit: int = Field(default=10, ge=1, le=100)

@app.get('/api/v1/health')
def health():
    return {'status':'ok','data_mode':'synthetic'}

@app.post('/api/v1/search')
def search(req: SearchRequest):
    if req.origin.upper() == req.destination.upper():
        raise HTTPException(422, 'Origin and destination must differ')
    routes, stats = rank(fixtures(req.departure_date), req.origin.upper(), req.destination.upper(), budget=req.max_api_calls, candidate_limit=req.candidate_limit, allow_rac=req.allow_rac)
    return {'data_mode':'SYNTHETIC','stats':stats,'routes':[
        {'total_fare_inr':r.total_fare,'duration_minutes':r.duration_minutes,'transfers':len(r.legs)-1,'legs':[
            {'mode':s.mode,'origin':s.origin,'destination':s.destination,'departure':s.depart.isoformat(),'arrival':s.arrive.isoformat(),'fare_inr':s.quoted_fare,'availability':s.availability} for s in r.legs
        ]} for r in routes]}

# Terminal-aware synthetic endpoint (v0.4). Existing search endpoint remains unchanged.
from routewise.terminal_planner import search as terminal_search, TERMINALS
class TerminalSearchRequest(BaseModel):
    origin_city:str=Field(min_length=2,max_length=8)
    destination_city:str=Field(min_length=2,max_length=8)
    departure_date:date
    allow_rac:bool=False
    max_intercity_legs:int=Field(default=3,ge=1,le=3)
    max_duration_hours:int=Field(default=72,ge=1,le=168)
@app.post('/api/v1/search-terminal')
def search_terminal(req:TerminalSearchRequest):
    origin,destination=req.origin_city.upper(),req.destination_city.upper()
    cities={t.city for t in TERMINALS.values()}
    if origin not in cities or destination not in cities or origin==destination:
        raise HTTPException(status_code=422,detail='Unknown or identical city')
    return {'data_mode':'SYNTHETIC','first_last_mile_included':False,
        'routes':terminal_search(req.departure_date,origin,destination,req.allow_rac,req.max_intercity_legs,req.max_duration_hours)}

# v0.5.2 SQLite-backed bounded graph search (synthetic snapshot only).
from routewise.sqlite_pipeline import run as run_graph_search
class GraphSearchRequest(BaseModel):
    origin_city:str=Field(min_length=2,max_length=8)
    destination_city:str=Field(min_length=2,max_length=8)
    departure_date:date
    allow_rac:bool=False
    max_intercity_legs:int=Field(default=3,ge=1,le=3)
    max_duration_hours:int=Field(default=72,ge=1,le=168)
    max_expansions:int=Field(default=2000,ge=1,le=20000)
    max_results:int=Field(default=10,ge=1,le=50)
@app.post('/api/v1/search-graph')
def search_graph(req:GraphSearchRequest):
    origin,destination=req.origin_city.upper(),req.destination_city.upper()
    known={t.city for t in TERMINALS.values()}
    if origin==destination or origin not in known or destination not in known:
        raise HTTPException(status_code=422,detail='Unknown or identical city')
    try:
        return run_graph_search(req.departure_date,origin,destination,req.max_expansions,
                                req.max_results,req.max_intercity_legs,req.max_duration_hours,req.allow_rac)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503,detail='Graph not initialized; run python -m routewise.sqlite_pipeline init') from exc
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
