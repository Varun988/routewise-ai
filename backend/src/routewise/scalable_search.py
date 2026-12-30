"""Bounded, time-dependent best-first search on synthetic terminal graph.
No live APIs. Estimated fare priority is not a guarantee of global cheapest.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date,datetime,timedelta
from heapq import heappush,heappop
from itertools import count
from time import perf_counter
import random
from .terminal_planner import TERMINALS,TRANSFERS,BUFFER,fixtures,Service

@dataclass(frozen=True)
class SearchLimits:
    max_expansions:int=2000
    max_intercity_legs:int=3
    max_duration_hours:int=72
    max_results:int=10

class TransportGraph:
    def __init__(self,services,transfers=TRANSFERS):
        self.services=defaultdict(list);self.transfers=defaultdict(list)
        for s in services:self.services[s.start].append(s)
        for t in transfers:self.transfers[t.start].append(t)
        for values in self.services.values():values.sort(key=lambda s:(s.fare,s.depart))

def search(graph,origin='BLR',destination='DEL',limits=SearchLimits(),allow_rac=False):
    if limits.max_expansions<0 or limits.max_intercity_legs<1 or limits.max_results<0:raise ValueError('Invalid limits')
    queue=[];serial=count();expanded=0;results=[]
    # priority, serial, terminal, now, start, fare, intercity_count, visited, legs
    for t in TERMINALS.values():
        if t.city==origin:heappush(queue,(0,next(serial),t.code,None,None,0,0,frozenset([t.code]),()))
    while queue and expanded<limits.max_expansions and len(results)<limits.max_results:
        _,_,at,now,start,cost,hops,visited,legs=heappop(queue)
        expanded+=1
        if legs and TERMINALS[at].city==destination:
            results.append({'total_fare_inr':cost,'duration_minutes':int((now-start).total_seconds()/60),
                            'intercity_legs':hops,'legs':list(legs)})
            continue
        if hops>=limits.max_intercity_legs:continue
        for t in graph.transfers.get(at,()):
            if now is None or t.end in visited:continue
            arrival=now+timedelta(minutes=t.minutes)
            leg={'kind':'LOCAL_TRANSFER','mode':'local','origin_terminal':t.start,'destination_terminal':t.end,
                 'departure':now.isoformat(),'arrival':arrival.isoformat(),'fare_inr':t.fare,'status':'ESTIMATED'}
            heappush(queue,(cost+t.fare,next(serial),t.end,arrival,start,cost+t.fare,hops,visited|{t.end},legs+(leg,)))
        for s in graph.services.get(at,()):
            if s.end in visited or s.status not in (('AVAILABLE','RAC') if allow_rac else ('AVAILABLE',)):continue
            if now is not None and s.depart<now+timedelta(minutes=BUFFER[s.mode]):continue
            first=start or s.depart
            if s.arrive-first>timedelta(hours=limits.max_duration_hours):continue
            leg={'kind':'INTERCITY','service_id':s.id,'mode':s.mode,'origin_terminal':s.start,'destination_terminal':s.end,
                 'departure':s.depart.isoformat(),'arrival':s.arrive.isoformat(),'fare_inr':s.fare,'status':s.status}
            heappush(queue,(cost+s.fare,next(serial),s.end,s.arrive,first,cost+s.fare,hops+1,visited|{s.end},legs+(leg,)))
    results.sort(key=lambda r:(r['total_fare_inr'],r['duration_minutes']))
    return {'routes':results,'expanded_states':expanded,'frontier_remaining':len(queue),
            'complete':not queue,'synthetic_only':True,'optimality_guaranteed':False}

def generate_services(n,day=date(2027,1,5),seed=42):
    """Deterministic synthetic scale fixture; base valid itineraries retained."""
    rng=random.Random(seed);base=datetime.combine(day,datetime.min.time())
    known=list(TERMINALS)
    services=list(fixtures(day))
    for i in range(n):
        a,b=rng.sample(known,2)
        if TERMINALS[a].city==TERMINALS[b].city:continue
        mode='flight' if TERMINALS[a].kind=='AIRPORT' and TERMINALS[b].kind=='AIRPORT' else 'train'
        dep=base+timedelta(hours=rng.randrange(0,60))
        arr=dep+timedelta(hours=rng.randrange(2,22))
        services.append(Service(f'SYN-{i}',mode,a,b,dep,arr,rng.randrange(400,7000),'AVAILABLE'))
    return services

def benchmark(sizes=(100,1000,10000),max_expansions=1500):
    output=[]
    for n in sizes:
        services=generate_services(n)
        t=perf_counter();graph=TransportGraph(services);built=(perf_counter()-t)*1000
        t=perf_counter();result=search(graph,limits=SearchLimits(max_expansions=max_expansions));elapsed=(perf_counter()-t)*1000
        output.append({'requested_synthetic_services':n,'actual_services':len(services),
                       'graph_build_ms':round(built,2),'search_ms':round(elapsed,2),
                       'expanded_states':result['expanded_states'],'results':len(result['routes']),
                       'best_inr':result['routes'][0]['total_fare_inr'] if result['routes'] else None,
                       'bounded':not result['complete']})
    return output
if __name__=='__main__':
    from pprint import pprint
    pprint(benchmark())
