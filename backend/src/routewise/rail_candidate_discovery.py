"""Discover bounded station-pair candidates from injected normalized schedules.
No live calls, no proof of service on the requested date, no fare estimates.
"""
from dataclasses import dataclass
from collections import defaultdict
from .providers.rail_schedule import RailSchedule
from .providers.rail_http import station

@dataclass(frozen=True)
class DiscoveryLimits:
    max_schedules:int=100
    max_hubs:int=3
    max_pairs:int=7

@dataclass(frozen=True)
class DiscoveryResult:
    pairs:tuple
    hubs:tuple
    schedules_considered:int
    incomplete:bool

def discover_pairs(schedules,origin,destination,*,limits=None):
    limits=limits or DiscoveryLimits()
    if not isinstance(limits,DiscoveryLimits) or any(type(x) is not int for x in (limits.max_schedules,limits.max_hubs,limits.max_pairs)):
        raise ValueError('Invalid discovery limits')
    if not 1<=limits.max_schedules<=1000 or not 0<=limits.max_hubs<=20 or not 1<=limits.max_pairs<=41:
        raise ValueError('Invalid discovery limits')
    station(origin);station(destination)
    if origin==destination:raise ValueError('Same station')
    if not isinstance(schedules,(tuple,list)):raise ValueError('Schedules must be a bounded sequence')
    if len(schedules)>limits.max_schedules:raise ValueError('Schedule budget exceeded')
    outgoing=defaultdict(set);incoming=defaultdict(set);considered=0;invalid=False
    for s in schedules:
        if not isinstance(s,RailSchedule) or s.cached:
            invalid=True;continue
        codes=tuple(stop.code for stop in s.stops)
        if len(codes)!=len(set(codes)) or len(codes)<2:
            invalid=True;continue
        considered+=1
        if origin in codes:
            i=codes.index(origin)
            for hub in codes[i+1:]:
                if hub!=destination:outgoing[hub].add(s.train_number)
        if destination in codes:
            j=codes.index(destination)
            for hub in codes[:j]:
                if hub!=origin:incoming[hub].add(s.train_number)
    # Require evidence of two distinct services; never infer an impossible
    # connection on a single train or infer any travel-date availability.
    candidates=[]
    for hub in outgoing.keys() & incoming.keys():
        if hub in (origin,destination):continue
        distinct=any(a!=b for a in outgoing[hub] for b in incoming[hub])
        if distinct:
            candidates.append((-(len(outgoing[hub])+len(incoming[hub])),hub))
    candidates.sort()
    hubs=tuple(h for _,h in candidates[:limits.max_hubs])
    pairs=[(origin,destination)]
    for hub in hubs:
        if len(pairs)+2>limits.max_pairs:break
        pairs.extend(((origin,hub),(hub,destination)))
    selected=tuple(pair[1] for pair in pairs[1::2])
    return DiscoveryResult(tuple(pairs),selected,considered,
                           invalid or len(candidates)>len(selected))

def run_discovered_rail_journey(planner,search_id,*,origin,destination,travel_date,
                                schedules,discovery_limits=None,**pipeline_options):
    from .rail_journey_pipeline import run_rail_journey
    discovery=discover_pairs(schedules,origin,destination,limits=discovery_limits)
    result=run_rail_journey(planner,search_id,origin=origin,destination=destination,
                            travel_date=travel_date,candidate_pairs=discovery.pairs,**pipeline_options)
    return {**result,'discovered_hubs':discovery.hubs,'discovery_incomplete':discovery.incomplete,
            'discovery_schedules_considered':discovery.schedules_considered,
            'note':'Schedule-catalog candidate discovery only; not exhaustive or live verified.'}
