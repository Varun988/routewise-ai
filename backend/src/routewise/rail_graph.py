"""Offline station-code graph for prevalidated railway legs.
No live calls, no synthetic mixing, no booking or global-optimality claim.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from heapq import heappush, heappop
from itertools import count
import re
from .providers.rail_leg import RailLeg

CODE=re.compile(r'^[A-Z0-9]{2,6}$')
@dataclass(frozen=True)
class RailGraphLimits:
    max_expansions:int=2000
    max_legs:int=3
    max_hours:int=72
    max_results:int=10
    min_connection_minutes:int=60

def _valid(leg, allow_rac):
    if not isinstance(leg,RailLeg):return False
    if not CODE.fullmatch(leg.origin) or not CODE.fullmatch(leg.destination) or leg.origin==leg.destination:return False
    if not re.fullmatch(r'[0-9]{5}',leg.train_number):return False
    if type(leg.fare_inr) is not int or leg.fare_inr<=0:return False
    if leg.depart.tzinfo is not None or leg.arrive.tzinfo is not None:return False
    if leg.arrive<=leg.depart:return False
    if leg.schedule_cached or leg.fare_cached or leg.availability_cached:return False
    if leg.status.startswith('AVAILABLE'):
        return True
    return allow_rac and leg.status.startswith('RAC')

def search_rail_legs(legs, origin, destination, *, limits=None, allow_rac=False):
    """Search only injected validated legs; no station-to-city inference.
    Returned routes are candidate itineraries, not booking-verified.
    """
    limits=limits or RailGraphLimits()
    vals=(limits.max_expansions,limits.max_legs,limits.max_hours,limits.max_results,limits.min_connection_minutes)
    if any(type(x) is not int for x in vals) or not (1<=limits.max_expansions<=100000 and 1<=limits.max_legs<=6 and 1<=limits.max_hours<=336 and 1<=limits.max_results<=50 and 0<=limits.min_connection_minutes<=720):
        raise ValueError('Invalid rail graph limits')
    if type(allow_rac) is not bool:raise ValueError('Invalid RAC policy')
    if not isinstance(origin,str) or not CODE.fullmatch(origin) or not isinstance(destination,str) or not CODE.fullmatch(destination) or origin==destination:
        raise ValueError('Invalid station pair')
    by_origin=defaultdict(list);rejected=0
    for leg in legs:
        if _valid(leg,allow_rac):by_origin[leg.origin].append(leg)
        else:rejected+=1
    for services in by_origin.values():services.sort(key=lambda x:(x.fare_inr,x.depart,x.train_number))
    queue=[];serial=count();results=[];expanded=0
    # Cost-priority queue, with no unverified local transfers.
    for leg in by_origin.get(origin,()):
        heappush(queue,(leg.fare_inr,next(serial),leg.destination,leg.arrive,leg.depart,
                        (leg,),frozenset((origin,leg.destination))))
    while queue and expanded<limits.max_expansions and len(results)<limits.max_results:
        fare,_,at,arrive,start,path,visited=heappop(queue)
        expanded+=1
        if at==destination:
            results.append({'total_fare_inr':fare,'duration_minutes':int((arrive-start).total_seconds()//60),
                            'intercity_legs':len(path),'legs':[{'kind':'INTERCITY','mode':'train',
                            'train_number':p.train_number,'origin_terminal':p.origin,'destination_terminal':p.destination,
                            'departure':p.depart.isoformat(),'arrival':p.arrive.isoformat(),
                            'fare_inr':p.fare_inr,'status':p.status,'travel_class':p.travel_class,
                            'quota':p.quota,'live_verified':False} for p in path]})
            continue
        if len(path)>=limits.max_legs:continue
        for leg in by_origin.get(at,()):
            if leg.destination in visited:continue
            if leg.depart<arrive+timedelta(minutes=limits.min_connection_minutes):continue
            if leg.arrive-start>timedelta(hours=limits.max_hours):continue
            heappush(queue,(fare+leg.fare_inr,next(serial),leg.destination,leg.arrive,start,
                            path+(leg,),visited|{leg.destination}))
    results.sort(key=lambda r:(r['total_fare_inr'],r['duration_minutes']))
    return {'data_mode':'PROVIDER_FIXTURE','live_verified':False,'optimality_guaranteed':False,
            'first_last_mile_included':False,'routes':results,'rejected_legs':rejected,
            'expanded_states':expanded,'frontier_remaining':len(queue),'complete':not queue}
