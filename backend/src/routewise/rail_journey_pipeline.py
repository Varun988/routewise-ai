"""Bounded rail comparison -> validated legs -> station graph.
Explicit candidate station pairs only. No nationwide discovery or live guarantee.
"""
from dataclasses import dataclass
from .providers.rail_compare import compare_rail, RailComparison
from .providers.rail_http import station
from .rail_graph import search_rail_legs, RailGraphLimits

@dataclass(frozen=True)
class RailPipelineLimits:
    max_pairs:int=6
    max_candidates_per_pair:int=3
    graph_limits:RailGraphLimits=RailGraphLimits()

def run_rail_journey(planner, search_id, *, origin, destination, travel_date,
                     candidate_pairs, travel_class='3A', quota='GN', allow_rac=False,
                     limits=None, cancellation_now=None, comparator=None):
    """Caller injects a budgeted planner and explicit station-pair candidates.
    Cancellation is mandatory for every candidate comparison. Failures are not silently eligible.
    """
    limits=limits or RailPipelineLimits()
    if not isinstance(limits,RailPipelineLimits) or type(limits.max_pairs) is not int or not 1<=limits.max_pairs<=20 or type(limits.max_candidates_per_pair) is not int or not 1<=limits.max_candidates_per_pair<=10:
        raise ValueError('Invalid railway pipeline limits')
    if not isinstance(search_id,str) or not search_id:raise ValueError('Invalid search ID')
    station(origin);station(destination)
    if origin==destination:raise ValueError('Same origin and destination')
    if not isinstance(candidate_pairs,(tuple,list)) or not 1<=len(candidate_pairs)<=limits.max_pairs:
        raise ValueError('Invalid candidate station pairs')
    pairs=[]
    for pair in candidate_pairs:
        if not isinstance(pair,(tuple,list)) or len(pair)!=2:raise ValueError('Invalid station pair')
        a,b=pair;station(a);station(b)
        if a==b:raise ValueError('Same station pair')
        if (a,b) not in pairs:pairs.append((a,b))
    compare=comparator or compare_rail
    legs=[];rejected=[];executed=0;incomplete=False
    for a,b in pairs:
        result=compare(planner,search_id,origin=a,destination=b,travel_date=travel_date,
                       travel_class=travel_class,quota=quota,allow_rac=allow_rac,
                       max_candidates=limits.max_candidates_per_pair,
                       fetch_cancellation=True,cancellation_now=cancellation_now)
        if not isinstance(result,RailComparison):raise TypeError('Invalid railway comparison result')
        executed+=result.executed
        incomplete=incomplete or result.incomplete
        legs.extend(result.journeys)
        rejected.extend((a,b,item) for item in result.rejected)
    ranked=search_rail_legs(legs,origin,destination,limits=limits.graph_limits,allow_rac=allow_rac)
    return {**ranked,'data_mode':'PROVIDER_FIXTURE','live_verified':False,
            'candidate_pairs_checked':len(pairs),'candidate_legs':len(legs),
            'provider_calls':executed,'provider_incomplete':incomplete,
            'rejected_comparisons':rejected,
            'note':'Explicit station-pair candidates only; no comprehensive route discovery or live booking guarantee.'}
