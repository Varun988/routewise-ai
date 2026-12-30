"""Synthetic, reproducible 24-city network. Not actual timetables or fares."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from collections import defaultdict
from heapq import heappop, heappush
from itertools import count
from time import perf_counter

# City labels are real place names; all generated services and terminal IDs are invented.
CITIES = ('Delhi','Mumbai','Bengaluru','Chennai','Hyderabad','Kolkata',
          'Ahmedabad','Jaipur','Pune','Nagpur','Surat','Lucknow',
          'Kanpur','Patna','Bhopal','Indore','Chandigarh','Amritsar',
          'Kochi','Thiruvananthapuram','Coimbatore','Visakhapatnam','Bhubaneswar','Guwahati')
MODES = ('train','bus','flight')

@dataclass(frozen=True)
class SyntheticService:
    id: str
    mode: str
    origin: str
    destination: str
    departure: datetime
    arrival: datetime
    fare_inr: int
    status: str

@dataclass(frozen=True)
class LocalTransfer:
    origin: str
    destination: str
    minutes: int
    fare_inr: int

@dataclass(frozen=True)
class Network:
    cities: tuple[str, ...]
    terminals: dict[str, str]
    services: tuple[SyntheticService, ...]
    transfers: tuple[LocalTransfer, ...]
    snapshot_date: date


def generate(day=date(2027, 1, 5), city_count=24, days=3):
    """Create a deterministic scheduled network; no random or provider calls."""
    if not 3 <= city_count <= len(CITIES) or not 1 <= days <= 7:
        raise ValueError('city_count 3..24 and days 1..7 required')
    cities = CITIES[:city_count]
    terminals = {f'C{i:02d}-{suffix}': city for i, city in enumerate(cities)
                 for suffix in ('RAIL','BUS','AIR')}
    transfers = []
    for i in range(city_count):
        for a,b,minutes,fare in [('RAIL','BUS',45,120),('BUS','AIR',75,250),('RAIL','AIR',95,300)]:
            x,y=f'C{i:02d}-{a}',f'C{i:02d}-{b}'
            transfers.extend((LocalTransfer(x,y,minutes,fare),LocalTransfer(y,x,minutes,fare)))
    services=[]
    # Ring, reverse ring and skip connections. A few flights jump farther.
    for d in range(days):
        for i in range(city_count):
            for mode, suffix, hop, hour, travel_hours, base in [
                ('train','RAIL',1,6,9,580),('train','RAIL',3,18,15,900),
                ('bus','BUS',1,9,7,440),('bus','BUS',2,21,11,670),
                ('flight','AIR',5,8,2,2300),('flight','AIR',9,16,3,3100)]:
                j=(i+hop)%city_count
                depart=datetime.combine(day+timedelta(days=d),datetime.min.time()).replace(hour=hour)
                depart+=timedelta(minutes=(i%4)*10)
                arrive=depart+timedelta(hours=travel_hours,minutes=(i%3)*15)
                fare=base+((i*37+d*19+hop*13)%180)
                status='AVAILABLE'
                if (i+3*d+hop)%17==0:
                    status='GNWL/6' if mode=='train' else 'SOLD_OUT'
                services.append(SyntheticService(f'SYN-{d}-{i}-{mode}-{hop}',mode,
                    f'C{i:02d}-{suffix}',f'C{j:02d}-{suffix}',depart,arrive,fare,status))
    return Network(cities,terminals,tuple(services),tuple(transfers),day)


def search_network(network, origin_city, destination_city, *, max_expansions=30000,
                   max_intercity_legs=4, max_results=10, max_hours=96,
                   min_connection_minutes=20):
    """Bounded time-dependent search, no claim of global optimality."""
    if origin_city not in network.cities or destination_city not in network.cities or origin_city==destination_city:
        raise ValueError('Unknown or identical city')
    if min(max_expansions,max_intercity_legs,max_results,max_hours) <= 0:
        raise ValueError('Limits must be positive')
    by_origin=defaultdict(list)
    for s in network.services:
        if s.status=='AVAILABLE':
            by_origin[s.origin].append(s)
    local=defaultdict(list)
    for t in network.transfers:
        local[t.origin].append(t)
    origin_terms=[k for k,v in network.terminals.items() if v==origin_city]
    destination_terms={k for k,v in network.terminals.items() if v==destination_city}
    start=datetime.combine(network.snapshot_date,datetime.min.time())
    q=[];seq=count()
    for terminal in origin_terms:
        heappush(q,(0,start,next(seq),terminal,0,(),frozenset([terminal]),0))
    results=[];expanded=0;seen=set()
    while q and expanded<max_expansions and len(results)<max_results:
        cost,now,_,terminal,legs,path,visited,transfers_used=heappop(q)
        key=(terminal,now,legs,transfers_used)
        if key in seen:continue
        seen.add(key);expanded+=1
        if terminal in destination_terms and legs:
            results.append({'total_fare_inr':cost,'duration_minutes':int((now-start).total_seconds()/60),
                            'intercity_legs':legs,'legs':list(path)})
            continue
        if (now-start).total_seconds()>max_hours*3600:continue
        if transfers_used<max_intercity_legs+1:
            for t in local[terminal]:
                end=now+timedelta(minutes=t.minutes)
                if t.destination in visited or (end-start).total_seconds()>max_hours*3600:continue
                segment={'kind':'LOCAL_TRANSFER','mode':'local','origin_terminal':terminal,
                         'destination_terminal':t.destination,'fare_inr':t.fare_inr,
                         'departure':now.isoformat(),'arrival':end.isoformat()}
                heappush(q,(cost+t.fare_inr,end,next(seq),t.destination,legs,path+(segment,),
                            visited|{t.destination},transfers_used+1))
        if legs>=max_intercity_legs:continue
        for s in by_origin[terminal]:
            # Allow initial departure; require connection buffer for subsequent services.
            buffer=timedelta(minutes=min_connection_minutes if legs else 0)
            if s.departure<now+buffer or s.destination in visited:continue
            if (s.arrival-start).total_seconds()>max_hours*3600:continue
            segment={'kind':'INTERCITY','mode':s.mode,'service_id':s.id,
                     'origin_terminal':s.origin,'destination_terminal':s.destination,
                     'fare_inr':s.fare_inr,'departure':s.departure.isoformat(),
                     'arrival':s.arrival.isoformat(),'status':s.status}
            heappush(q,(cost+s.fare_inr,s.arrival,next(seq),s.destination,legs+1,
                        path+(segment,),visited|{s.destination},transfers_used))
    results.sort(key=lambda r:(r['total_fare_inr'],r['duration_minutes']))
    return {'routes':results,'expanded_states':expanded,'frontier_remaining':len(q),
            'bounded':True,'optimality_guaranteed':False,'synthetic_only':True}


def benchmark():
    report=[]
    for cities in (6,12,24):
        t=perf_counter();net=generate(city_count=cities)
        build_ms=round((perf_counter()-t)*1000,2)
        t=perf_counter();out=search_network(net,net.cities[0],net.cities[-1])
        search_ms=round((perf_counter()-t)*1000,2)
        report.append({'cities':cities,'terminals':len(net.terminals),'services':len(net.services),
                       'local_transfers':len(net.transfers),'build_ms':build_ms,
                       'search_ms':search_ms,'expanded_states':out['expanded_states'],
                       'results':len(out['routes']),'best_inr':out['routes'][0]['total_fare_inr'] if out['routes'] else None,
                       'synthetic_only':True})
    return report

if __name__=='__main__':
    from pprint import pprint
    pprint(benchmark())
