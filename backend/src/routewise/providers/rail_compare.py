"""Bounded railway comparison using an injected RequestPlanner.

Never constructs a live client. Callers must provide a configured planner.
Not wired into the synthetic API pipeline. Results are not booking guarantees.
"""
from dataclasses import dataclass
from datetime import date
from .rail_http import RailOperation
from .request_planner import Lookup
from .rail_schedule import normalize_schedule,ScheduleDataError
from .rail_ticket import normalize_fare,normalize_availability,TicketDataError
from .rail_leg import compose_rail_leg,RailLegError
from .rail_cancellation import check_cancellation

@dataclass(frozen=True)
class RailComparison:
    journeys:tuple
    rejected:tuple
    incomplete:bool
    executed:int
    live_verified:bool=False
    observations:tuple=()
    candidate_audit:object=None


def compare_rail(planner,search_id,*,origin,destination,travel_date,travel_class='3A',quota='GN',max_candidates=3,allow_rac=False,require_cancellation=False,cancellation_snapshot=None,cancellation_now=None,fetch_cancellation=False,diagnostic_categories=False,allow_indicative_fares=False,candidate_numbers=None):
    if not isinstance(search_id,str) or not search_id:
        raise ValueError('search_id required')
    if type(max_candidates) is not int or not 1<=max_candidates<=10:
        raise ValueError('max_candidates must be 1..10')
    if isinstance(travel_date,str):
        travel_date=date.fromisoformat(travel_date)
    if not isinstance(travel_date,date):
        raise ValueError('Invalid travel date')
    if type(allow_rac) is not bool or type(allow_indicative_fares) is not bool:
        raise ValueError('Invalid RAC policy')
    # Reuse existing rail client validation before any planner call.
    from .rail_http import station,token
    station(origin);station(destination);token(travel_class);token(quota)
    if origin==destination:
        raise ValueError('Same origin and destination')
    candidate_audit=None
    if candidate_numbers is None:
        search=Lookup('train',RailOperation('search',(origin,destination,travel_date.isoformat())))
        batch=planner.execute(search_id,[search])
        executed=batch.executed
        if search not in batch.quotes:
            return RailComparison((),(('search','unavailable'),),True,executed)
        response=batch.quotes[search]
        if not isinstance(response,dict) or response.get('success') is not True or not isinstance(response.get('data'),list):
            return RailComparison((),(('search','invalid response'),),True,executed)
        from .rail_candidate_audit import audit_search_candidates
        candidate_audit=audit_search_candidates(response['data'],origin=origin,
                                                 destination=destination,max_candidates=max_candidates)
        numbers=list(candidate_audit.selected)
        incomplete=batch.incomplete
    else:
        # Explicit research candidates bypass SEARCH only; each must still pass
        # schedule, fare, availability, composition and cancellation validation.
        if (not isinstance(candidate_numbers,tuple) or len(candidate_numbers)>max_candidates or
            len(candidate_numbers)!=len(set(candidate_numbers)) or
            any(not isinstance(n,str) or len(n)!=5 or not n.isascii() or not n.isdigit()
                for n in candidate_numbers)):
            raise ValueError('Invalid explicit railway candidates')
        numbers=list(candidate_numbers)
        executed=0
        incomplete=False
    journeys=[];rejected=[];observations=[]
    for number in numbers:
        ops=(
            RailOperation('schedule',(number,)),
            RailOperation('fare',(number,origin,destination,travel_class,quota)),
            RailOperation('availability',(number,origin,destination,travel_date.isoformat(),travel_class,quota)),
        )
        lookups=[Lookup('train',op) for op in ops]
        result=planner.execute(search_id,lookups)
        executed+=result.executed
        if result.incomplete or len(result.quotes)!=3:
            incomplete=True;rejected.append((number,'provider incomplete'));continue
        stage='SCHEDULE'
        try:
            schedule=normalize_schedule(result.quotes[lookups[0]])
            stage='FARE'
            fare=normalize_fare(result.quotes[lookups[1]],train=number,origin=origin,destination=destination,travel_class=travel_class,quota=quota)
            stage='AVAILABILITY'
            availability=normalize_availability(result.quotes[lookups[2]],train=number,origin=origin,destination=destination,travel_date=travel_date,travel_class=travel_class,quota=quota,allow_rac=allow_rac)
            observations.append((number,availability.status,availability.category,availability.eligible,availability.cached,fare.amount_inr,fare.cached))
            stage='LEG_COMPOSITION'
            leg=compose_rail_leg(schedule,fare,availability,allow_rac=allow_rac,allow_cached_fare=allow_indicative_fares)
        except RailLegError as exc:
            # A provider-supplied cached fare is not a transport failure.
            # Preserve the fail-closed exclusion and a safe, fixed reason.
            if str(exc) == 'Fare freshness unverified':
                rejected.append((number, 'fare freshness unverified'))
            else:
                rejected.append((number,'validation failed:'+stage if diagnostic_categories else 'validation failed'))
            continue
        except (ScheduleDataError,TicketDataError,ValueError):
            rejected.append((number,'validation failed:'+stage if diagnostic_categories else 'validation failed'));continue
        if require_cancellation or fetch_cancellation:
            from datetime import timedelta
            boarding_stop=next(stop for stop in schedule.stops if stop.code==origin)
            service_date=leg.depart.date()-timedelta(days=boarding_stop.departure_minute//1440)
            codes=tuple(stop.code for stop in schedule.stops)
            if fetch_cancellation:
                from .rail_cancellation_lookup import lookup_cancellation
                check=lookup_cancellation(planner,search_id,train_number=number,service_date=service_date,
                                          boarding=origin,destination=destination,station_codes=codes,now=cancellation_now)
                executed+=check.executed
                incomplete=incomplete or check.incomplete
                decision=check.decision
            else:
                decision=check_cancellation(cancellation_snapshot,train_number=number,service_date=service_date,
                                            boarding=origin,destination=destination,station_codes=codes,now=cancellation_now)
            if not decision.permitted:
                rejected.append((number,'cancellation unverified or affecting'))
                continue
        journeys.append(leg)
    journeys.sort(key=lambda leg:(leg.fare_inr,leg.arrive-leg.depart,leg.train_number))
    return RailComparison(tuple(journeys),tuple(rejected),incomplete,executed,observations=tuple(observations),candidate_audit=candidate_audit)
