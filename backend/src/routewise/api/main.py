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


# RouteWise v0.6.3 mock validated search endpoint
from routewise.validated_pipeline import run_validated

@app.post('/api/v1/search-validated')
def search_validated(req: GraphSearchRequest):
    origin, destination = req.origin_city.upper(), req.destination_city.upper()
    known = {t.city for t in TERMINALS.values()}
    if origin == destination or origin not in known or destination not in known:
        raise HTTPException(status_code=422, detail='Unknown or identical city')
    try:
        return run_validated(req.departure_date, origin, destination,
                             req.max_expansions, req.max_results,
                             req.max_intercity_legs, req.max_duration_hours,
                             req.allow_rac)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail='Graph not initialized') from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# RouteWise v0.9.0: separately gated railway search. Synthetic endpoints unchanged.
from routewise.rail_mvp import run_rail_mvp, RailLiveDisabled
class RailMvpRequest(BaseModel):
    origin_station:str=Field(min_length=2,max_length=6)
    destination_station:str=Field(min_length=2,max_length=6)
    departure_date:date
    travel_class:str='3A'
    quota:str='GN'
    allow_rac:bool=False
    max_candidates:int=Field(default=2,ge=1,le=3)

@app.post('/api/v1/search-rail')
def search_rail(req:RailMvpRequest):
    try:
        return run_rail_mvp(origin=req.origin_station,destination=req.destination_station,
                            travel_date=req.departure_date,travel_class=req.travel_class,
                            quota=req.quota,allow_rac=req.allow_rac,max_candidates=req.max_candidates)
    except RailLiveDisabled as exc:
        raise HTTPException(status_code=503,detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


# RouteWise v0.9.3: offline unified multimodal API.
class MultimodalSearchRequest(BaseModel):
    origin_city: str = Field(min_length=2, max_length=8)
    destination_city: str = Field(min_length=2, max_length=8)
    departure_date: date
    allow_rac: bool = False
    priority: str = 'CHEAPEST'
    max_intercity_legs: int = Field(default=3, ge=1, le=3)
    max_duration_hours: int = Field(default=72, ge=1, le=168)
    max_results: int = Field(default=10, ge=1, le=50)

@app.post('/api/v1/search-multimodal')
def search_multimodal(req: MultimodalSearchRequest):
    origin = req.origin_city.strip().upper()
    destination = req.destination_city.strip().upper()
    cities = {t.city for t in TERMINALS.values()}
    if origin not in cities or destination not in cities or origin == destination:
        raise HTTPException(status_code=422, detail='Unknown or identical city')
    priority = req.priority.upper()
    if priority not in ('CHEAPEST', 'FASTEST'):
        raise HTTPException(status_code=422, detail='priority must be CHEAPEST or FASTEST')
    candidates = terminal_search(req.departure_date, origin, destination,
                                 req.allow_rac, req.max_intercity_legs,
                                 req.max_duration_hours)
    # Existing terminal-aware engine includes estimated local transfers as explicit legs.
    key = ((lambda r: (r['total_fare_inr'], r['duration_minutes'], len(r['legs'])))
           if priority == 'CHEAPEST' else
           (lambda r: (r['duration_minutes'], r['total_fare_inr'], len(r['legs']))))
    ordered = sorted(candidates, key=key)
    routes = []
    for candidate in ordered[:req.max_results]:
        legs = []
        for item in candidate['legs']:
            leg = dict(item)
            leg['data_mode'] = 'SYNTHETIC'
            leg['live_verified'] = False
            # Explicitly expose the transport mode and both exact terminals.
            legs.append(leg)
        routes.append({'total_fare_inr': candidate['total_fare_inr'],
                       'duration_minutes': candidate['duration_minutes'],
                       'transfers': max(0, candidate['intercity_legs'] - 1),
                       'intercity_legs': candidate['intercity_legs'],
                       'legs': legs, 'live_verified': False})
    return {'data_mode': 'SYNTHETIC', 'live_verified': False,
            'optimality_guaranteed': False, 'first_last_mile_included': False,
            'priority': priority, 'candidate_count': len(ordered),
            'returned_count': len(routes), 'routes': routes,
            'note': 'Illustrative synthetic schedules, fares and availability. Not bookable or live-verified.'}

# Opt-in v0.12.1 route; existing endpoints unchanged.
from routewise.api.v2 import router as routewise_v2_router
app.include_router(routewise_v2_router)

# Optional curated offline network; no live provider calls.
from routewise.api.v2_config import configure_v2_from_env
configure_v2_from_env(app)
from routewise.api.system_a_integration import configure_system_a
configure_system_a(app)

# Explicitly gated provider initialization. No calls at import.
from routewise.api.live_startup import configure_live_v2
configure_live_v2(app)

from routewise.api.conversation_agents import router as conversation_agent_router
app.include_router(conversation_agent_router)


# Explicit opt-in synthetic demonstration. Never registered by default.
# This child app is isolated from production app.state.routewise_v2.
from routewise.core.config import get_settings as _routewise_demo_settings
if _routewise_demo_settings().routewise_dev_synthetic_demo:
    from fastapi import Request as _DemoRequest
    from routewise.api.v2 import V2Request as _DemoV2Request, search_v2 as _demo_existing_search
    from routewise.fixtures import demo_v2_config as _demo_v2_config
    _demo_app=FastAPI(title='RouteWise synthetic development demo')
    _demo_app.state.routewise_v2=_demo_v2_config()

    @_demo_app.post('/search-v2')
    def _demo_search(body: _DemoV2Request, request: _DemoRequest):
        if (body.origin.strip().casefold()!='delhi' or
                body.destination.strip().casefold()!='bengaluru' or
                body.departure_date.isoformat()!='2027-01-20'):
            raise HTTPException(status_code=422,
                detail='Synthetic demo supports only Delhi to Bengaluru on 2027-01-20')
        response=_demo_existing_search(body,request)
        response['data_mode']='SYNTHETIC'
        response['live_verified']=False
        response['booking_guaranteed']=False
        response['synthetic_demo']=True
        for route in response['routes']:
            for leg in route['legs']:
                leg['data_mode']='SYNTHETIC'
                leg['provider']='SYNTHETIC_DEMO'
        return response

    app.mount('/api/v1/demo',_demo_app)
