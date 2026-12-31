'''Provider-agnostic, fail-closed multimodal LIVE inventory coordinator.

All inventory must be supplied by bound provider callbacks. Static research is
never accepted as live inventory. No network calls occur in this module itself.
Existing provider budget guards MUST be enforced in adapters in addition to
this coordinator-level per-search cap.
'''
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Callable, Mapping

MODES = ('TRAIN','BUS','FLIGHT')


@dataclass(frozen=True)
class Leg:
    mode: str
    origin: str
    destination: str
    departure: datetime
    arrival: datetime
    fare_inr: Decimal
    departure_terminal: str
    arrival_terminal: str
    service_id: str
    provider: str
    verified_live: bool


def _time(value):
    if not isinstance(value, str):
        raise ValueError('timestamp must be ISO-8601 string')
    value = datetime.fromisoformat(value)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('timestamps require explicit timezone offset')
    return value


def validate_leg(row, mode, origin, destination):
    if not isinstance(row, Mapping) or row.get('verified_live') is not True:
        raise ValueError('missing verified live evidence')
    if row.get('mode') != mode or row.get('origin') != origin or row.get('destination') != destination:
        raise ValueError('leg endpoints or mode do not match query')
    departure, arrival = _time(row.get('departure')), _time(row.get('arrival'))
    if arrival <= departure:
        raise ValueError('arrival must be after departure')
    try:
        fare = Decimal(str(row['fare_inr']))
    except (KeyError, InvalidOperation, TypeError):
        raise ValueError('invalid fare') from None
    if not fare.is_finite() or fare < 0:
        raise ValueError('invalid fare')
    for field in ('departure_terminal','arrival_terminal','service_id','provider'):
        if not isinstance(row.get(field),str) or not row[field].strip():
            raise ValueError('missing '+field)
    return Leg(mode,origin,destination,departure,arrival,fare,
               row['departure_terminal'],row['arrival_terminal'],row['service_id'],row['provider'],True)


def search_live_multimodal(origin, destination, departure_date, *, providers,
                           via=(), allowed_modes=MODES, max_provider_calls=12,
                           max_results=20, min_transfer_minutes=90,
                           max_duration_hours=72, max_fare_inr=None):
    '''Search direct and one-intermediate routes using bound provider callbacks.

    providers: mapping MODE -> callable(origin,destination,departure_date)->iterable of rows.
    Callback MUST enforce its own persistent rate, cost, timeout and cache guards.
    No speculative station/airport transfers: terminals must match exactly.
    '''
    if not isinstance(origin,str) or not isinstance(destination,str) or not origin.strip() or not destination.strip() or origin == destination:
        raise ValueError('distinct city identifiers required')
    if not isinstance(departure_date,str):
        raise ValueError('departure_date must be YYYY-MM-DD')
    try:
        datetime.strptime(departure_date,'%Y-%m-%d')
    except ValueError:
        raise ValueError('departure_date must be YYYY-MM-DD') from None
    if type(max_provider_calls) is not int or not 1 <= max_provider_calls <= 100:
        raise ValueError('max_provider_calls must be 1..100')
    if type(max_results) is not int or not 1 <= max_results <= 100:
        raise ValueError('max_results must be 1..100')
    if type(min_transfer_minutes) is not int or not 0 <= min_transfer_minutes <= 1440:
        raise ValueError('invalid transfer buffer')
    if not isinstance(max_duration_hours,(int,float)) or not 1 <= max_duration_hours <= 240:
        raise ValueError('invalid duration limit')
    budget = None if max_fare_inr is None else Decimal(str(max_fare_inr))
    if budget is not None and (not budget.is_finite() or budget < 0):
        raise ValueError('invalid budget')
    modes = tuple(dict.fromkeys(allowed_modes))
    if not modes or any(mode not in MODES for mode in modes):
        raise ValueError('unknown mode')
    via = tuple(dict.fromkeys(via))
    if len(via) > 6 or any(not isinstance(city,str) or not city.strip() or city in (origin,destination) for city in via):
        raise ValueError('invalid via cities')
    if not isinstance(providers,Mapping):
        raise ValueError('providers must be a mapping')
    # Deduplicated, bounded query plan. No implicit fallback to historical data.
    pairs = [(origin,destination)] + [(origin,city) for city in via] + [(city,destination) for city in via]
    plan = list(dict.fromkeys((mode,a,b) for a,b in pairs for mode in modes))
    inventory = {}
    issues = []
    calls = 0
    for mode,a,b in plan:
        if calls >= max_provider_calls:
            issues.append({'mode':mode,'origin':a,'destination':b,'reason':'SEARCH_CALL_BUDGET_EXHAUSTED'})
            continue
        callback = providers.get(mode)
        if not callable(callback):
            issues.append({'mode':mode,'origin':a,'destination':b,'reason':'PROVIDER_NOT_BOUND'})
            continue
        calls += 1
        try:
            rows = callback(a,b,departure_date)
            if not isinstance(rows,(list,tuple)) or len(rows) > 200:
                raise ValueError('provider must return <=200 rows')
            legs=[]
            for row in rows:
                try:
                    leg=validate_leg(row,mode,a,b)
                    if leg.departure.date().isoformat() != departure_date:
                        raise ValueError('departure date mismatch')
                    legs.append(leg)
                except (ValueError,KeyError,TypeError) as exc:
                    issues.append({'mode':mode,'origin':a,'destination':b,'reason':'INVALID_LIVE_ROW'})
            inventory[(mode,a,b)]=legs
        except Exception:
            issues.append({'mode':mode,'origin':a,'destination':b,'reason':'PROVIDER_FAILURE'})
    def get(a,b):
        return [leg for mode in modes for leg in inventory.get((mode,a,b),())]
    journeys=[]
    def add(legs):
        first,last=legs[0],legs[-1]
        duration=(last.arrival-first.departure).total_seconds()/3600
        fare=sum((leg.fare_inr for leg in legs),Decimal('0'))
        if duration > max_duration_hours or (budget is not None and fare > budget):
            return
        journeys.append({'legs':[{'mode':x.mode,'origin':x.origin,'destination':x.destination,
             'departure':x.departure.isoformat(),'arrival':x.arrival.isoformat(),
             'fare_inr':str(x.fare_inr),'departure_terminal':x.departure_terminal,
             'arrival_terminal':x.arrival_terminal,'service_id':x.service_id,'provider':x.provider}
             for x in legs], 'total_fare_inr':str(fare),'duration_hours':round(duration,3),
             'status':'LIVE_PROVIDER_REPORTED_UNREVALIDATED'})
    for leg in get(origin,destination):
        add([leg])
    for city in via:
        for first in get(origin,city):
            for second in get(city,destination):
                # Different terminals require an independently verified local transfer.
                if first.arrival_terminal != second.departure_terminal:
                    continue
                wait=(second.departure-first.arrival).total_seconds()/60
                if wait < min_transfer_minutes or wait > 1440:
                    continue
                add([first,second])
    journeys.sort(key=lambda x:(Decimal(x['total_fare_inr']),x['duration_hours'],len(x['legs'])))
    return {'journeys':journeys[:max_results],'provider_calls':calls,
            'planned_queries':len(plan),'issues':issues,
            'status':'LIVE_PROVIDER_REPORTED_UNREVALIDATED' if journeys else 'NO_VERIFIED_LIVE_JOURNEYS',
            'note':'Provider callbacks must enforce persistent budgets, caching, rate limits and credential safeguards. No live calls unless bound.'}
