"""Opt-in provider binding; WL/RAC observations never become eligible routes."""
from dataclasses import dataclass
from uuid import uuid4
from .live_v2_binding import with_live_provider_adapters
from .live_quote_adapters import make_curated_bus_search
from .providers.kiwi_mcp import search_direct_flights
from .providers.rail_compare import compare_rail
from .provider_adapters import make_rail_search
from .providers.rail_http import station, token

@dataclass(frozen=True)
class RailObservation:
    train_number: str
    origin: str
    destination: str
    journey_date: object
    travel_class: str
    quota: str
    status: str
    category: str
    eligible: bool
    availability_cached: bool
    fare_inr: int
    fare_cached: bool

class RailObservationSink:
    def __init__(self):
        self.items=[]
    def clear(self):
        self.items.clear()

def make_observed_rail_search(planner,sink,*,allowed_stations,travel_class='3A',quota='GN',max_candidates=1,allow_rac=False,allow_indicative_fares=False):
    if not isinstance(sink,RailObservationSink) or not callable(getattr(planner,'execute',None)):
        raise ValueError('Planner and observation sink required')
    stations=frozenset(station(s) for s in allowed_stations)
    if not stations or type(max_candidates) is not int or not 1<=max_candidates<=10:
        raise ValueError('Invalid station/candidate configuration')
    token(travel_class);token(quota)
    def compare(*,origin,destination,journey_date):
        source,target=station(origin.upper()),station(destination.upper())
        if source not in stations or target not in stations or source==target:
            raise ValueError('Station not in allowlist')
        result=compare_rail(planner,'v2-rail-'+uuid4().hex,origin=source,destination=target,
            travel_date=journey_date,travel_class=travel_class,quota=quota,
            max_candidates=max_candidates,allow_rac=allow_rac,
            allow_indicative_fares=allow_indicative_fares)
        for number,status,category,eligible,cached,fare,fare_cached in result.observations:
            sink.items.append(RailObservation(number,source,target,journey_date,travel_class,quota,
                status,category,eligible,cached,fare,fare_cached))
        return result
    return make_rail_search(compare,allow_rac=allow_rac,allow_indicative_fares=allow_indicative_fares)

def bind_multimodal(config,*,rail_search=None,bus_selections=None,bus_point_mappings=None,
                    flight_search=search_direct_flights,enable_kiwi=False,
                    max_calls_per_window=3,max_calls_per_session=6,bus_quote_call=None):
    bus_search=None
    if bus_selections is not None:
        if not bus_point_mappings:
            raise ValueError('Reviewed bus point mappings required')
        kwargs={} if bus_quote_call is None else {'quote_call':bus_quote_call}
        bus_search=make_curated_bus_search(bus_selections,**kwargs)
    elif bus_point_mappings:
        raise ValueError('Bus mappings without selections')
    return with_live_provider_adapters(config,rail_search=rail_search,
        bus_search=bus_search,bus_point_mappings=bus_point_mappings,
        flight_search=flight_search if enable_kiwi else None,
        enable_kiwi=enable_kiwi,max_calls_per_window=max_calls_per_window,
        max_calls_per_session=max_calls_per_session)
