from routewise.core.config import get_settings
from routewise.e2e_guard_audit import summarize_plan
from routewise.city_level_recommendations import build_preferred_city_candidates
"""Opt-in v2 HTTP adapter for existing RouteWise search; no new routing logic.

The host app must configure app.state.routewise_v2 with V2Config. No live
provider calls or default network are installed by this module.
"""
from dataclasses import dataclass
from uuid import uuid4
from datetime import date, datetime
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, LocationResolutionError
from routewise.provider_guard import ProviderGuard
from routewise.provider_adapters import rail_rac_request_scope
from routewise.journey_preferences import TravelPreferences
from routewise.multimodal import Mode
from routewise.provider_topology_discovery import search_with_topology_source
from routewise.intercity_highlights_v0151 import highlight_options

router = APIRouter()

@dataclass(frozen=True)
class V2Config:
    edges: tuple[NetworkEdge, ...]
    registry: LocationRegistry
    guard: ProviderGuard
    flight_search: object = None
    bus_search: object = None
    rail_search: object = None
    allow_live_flights: bool = False
    max_queries: int = 20
    max_executions: int = 20
    curated_bus_coverage: frozenset | None = None

    def __post_init__(self):
        if (not isinstance(self.registry, LocationRegistry) or
            not isinstance(self.guard, ProviderGuard) or
            any(not isinstance(e, NetworkEdge) for e in self.edges)):
            raise ValueError('Invalid v2 configuration')
        if any(x is not None and not callable(x) for x in
               (self.flight_search, self.bus_search, self.rail_search)):
            raise ValueError('Invalid adapter')
        if type(self.allow_live_flights) is not bool or type(self.max_queries) is not int or not 1 <= self.max_queries <= 20 or type(self.max_executions) is not int or not 1 <= self.max_executions <= 20:
            raise ValueError('Invalid v2 execution controls')

class V2Request(BaseModel):
    origin: str = Field(min_length=1, max_length=120)
    destination: str = Field(min_length=1, max_length=120)
    departure_date: date
    priority: str = 'CHEAPEST'
    allow_rac: bool = False
    max_transfers: int = Field(default=2, ge=0, le=3)
    max_results: int = Field(default=10, ge=1, le=10)
    max_fare_paise: int | None = Field(default=None, ge=0)
    max_duration_minutes: int | None = Field(default=None, gt=0)
    allowed_modes: list[str] | None = None
    allow_unknown_availability: bool = True
    arrive_by: datetime | None = None


def _safe_provider_failure_types(outcomes):
    """Aggregate exception class names, never messages, raw payloads or credentials."""
    import re
    counts={}
    for outcome in outcomes:
        if getattr(outcome,'status',None)!='FAILED':
            continue
        name=getattr(outcome,'error_type',None)
        if not isinstance(name,str) or re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,79}',name) is None:
            name='UNKNOWN'
        counts[name]=counts.get(name,0)+1
    return dict(sorted(counts.items()))

def _route_json(route):
    return {
        'total_fare_paise': route.total_fare_paise,
        'duration_minutes': route.duration_minutes,
        'transfers': len(route.legs)-1,
        'schedule_feasible': route.schedule_feasible,
        'verified_itinerary': False,
        'booking_guaranteed': False,
        'legs': [{
            'mode': x.mode.value, 'provider': x.provider, 'service_id': x.service_id,
            'origin_stop': x.origin_stop, 'destination_stop': x.destination_stop,
            'departure': x.departure.isoformat(), 'arrival': x.arrival.isoformat(),
            'fare_paise': x.fare_paise, 'availability': x.availability_status,
            'data_mode': x.data_mode, 'observed_at': x.observed_at.isoformat(),
        } for x in route.legs],
        'local_transfers': [None if t is None else {
            'origin_stop': t.origin_stop, 'destination_stop': t.destination_stop,
            'duration_minutes': t.duration_minutes, 'fare_paise': t.fare_paise,
        } for t in route.transfers],
    }

@router.post('/api/v1/search-v2')
def search_v2(body: V2Request, request: Request):
    config = getattr(request.app.state, 'routewise_v2', None)
    if not isinstance(config, V2Config):
        raise HTTPException(status_code=503, detail='V2 network and provider configuration unavailable')
    priority = body.priority.strip().upper()
    if priority not in ('CHEAPEST', 'FASTEST'):
        raise HTTPException(status_code=422, detail='Invalid priority')
    if body.allowed_modes is None:
        allowed = frozenset(Mode)
    else:
        if not body.allowed_modes:
            raise HTTPException(status_code=422, detail='allowed_modes must not be empty')
        try:
            allowed = frozenset(Mode(item.strip().upper()) for item in body.allowed_modes)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=422, detail='Unsupported travel mode')
    if body.arrive_by is not None and (body.arrive_by.tzinfo is None or body.arrive_by.utcoffset() is None):
        raise HTTPException(status_code=422, detail='arrive_by requires timezone')
    prefs = TravelPreferences(priority=priority, allow_rac=body.allow_rac,
                              max_transfers=body.max_transfers,
                              max_fare_paise=body.max_fare_paise,
                              max_duration_minutes=body.max_duration_minutes,
                              allowed_modes=allowed,
                              allow_unknown_availability=body.allow_unknown_availability,
                              arrive_by=body.arrive_by)
    try:
        from routewise.api.system_a_integration import search_with_system_a
        with config.guard.search_scope('v2-' + uuid4().hex), rail_rac_request_scope(body.allow_rac):
            topology, candidates, result = search_with_system_a(
                config.edges, system_a_db=getattr(request.app.state, "routewise_system_a_db", None), origin=body.origin, destination=body.destination,
                journey_date=body.departure_date, registry=config.registry,
                guard=config.guard, preferences=prefs,
                source=None, enable_source=False,
                flight_search=config.flight_search, bus_search=config.bus_search,
                rail_search=config.rail_search, allow_live_flights=config.allow_live_flights,
                max_queries=config.max_queries, max_executions=config.max_executions,
                max_results=body.max_results,
                curated_bus_coverage=config.curated_bus_coverage)
    except (LocationResolutionError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        'data_mode': 'UNVERIFIED_PROVIDER_PREVIEW',
        'complete': result.complete,
        'warnings': list(result.warnings),
        'live_verified': False, 'booking_guaranteed': False,
        'optimality_guaranteed': False, 'first_last_mile_included': False,
        'priority': priority, 'candidate_cities': list(candidates.cities),
        'search_coverage': {
            'planned_queries': len(result.plan.queries),
            'attempted_queries': result.execution.attempted,
            'skipped_queries': result.execution.skipped,
            'failed_queries': result.execution.failed,
            'inventory_previews': len(result.execution.inventory),
            'cached_provider_queries': sum(o.status == 'OK' and o.from_cache for o in result.execution.outcomes),
            'execution_truncated': result.execution.truncated,
            'optimality_guaranteed': False,
        },
        # Non-routable observations. Only existing validated comparison stages
        # may contribute; absent records do not mean no trains operate.
        'rail_discovery': list(result.execution.rail_discovery),
        'provider_coverage': {
            'planned_modes': sorted({q.mode for q in result.plan.queries}),
            'successful_modes': sorted({o.query.mode for o in result.execution.outcomes if o.status == 'OK'}),
            'outcome_counts': {status: sum(o.status == status for o in result.execution.outcomes) for status in sorted({o.status for o in result.execution.outcomes})},
            'failure_type_counts': _safe_provider_failure_types(result.execution.outcomes),
            'query_plan_safety': summarize_plan(result.plan),
            'inventory_modes': sorted({p.mode.value for p in result.execution.inventory}),
            'planned_without_inventory': sorted({q.mode for q in result.plan.queries} - {p.mode.value for p in result.execution.inventory}),
        },
        'city_level_candidates': build_preferred_city_candidates(result.execution.inventory, config.registry, body.origin, body.destination, preferences=prefs, max_results=body.max_results),
        'returned_count': len(result.routes),
        'conditional_routes': list(result.conditional_routes),
        'conditional_route_count': len(result.conditional_routes),
        'routes': [_route_json(r) for r in result.routes],
        'city_connection_candidates': list(result.city_connection_candidates),
        'city_connection_candidate_count': len(result.city_connection_candidates),
        'intercity_comparisons': list(result.intercity_comparisons),
        'intercity_comparison_count': len(result.intercity_comparisons),
        'intercity_highlights': highlight_options(result.routes, result.city_connection_candidates),
    }

# RouteWise v0.16.1: bounded nationwide research evidence, never live inventory
from os import getenv as _routewise_getenv
from routewise.nationwide_research_evidence import discover as _routewise_discover
class NationwideEvidenceRequest(BaseModel):
    origin_node: str = Field(min_length=1,max_length=120)
    destination_node: str = Field(min_length=1,max_length=120)
    max_hops: int = Field(default=3,ge=1,le=4)
    max_results: int = Field(default=5,ge=1,le=10)
@router.post('/api/v1/research/nationwide')
def research_nationwide(body: NationwideEvidenceRequest):
    path=get_settings().routewise_research_graph_db
    if not path:raise HTTPException(503,'Research graph not configured')
    try:return _routewise_discover(path,body.origin_node,body.destination_node,body.max_hops,body.max_results)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
