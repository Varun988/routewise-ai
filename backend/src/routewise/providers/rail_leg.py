"""Compose validated railway legs from normalized schedule, fare and availability.

This is an offline adapter, not a live-provider pipeline. No cancellation,
provider freshness, or booking guarantee is implied.
"""
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta
from .rail_schedule import RailSchedule
from .rail_ticket import FareQuote,AvailabilityDecision

class RailLegError(ValueError):
    pass

@dataclass(frozen=True)
class RailLeg:
    train_number:str
    origin:str
    destination:str
    depart:datetime
    arrive:datetime
    fare_inr:int
    travel_class:str
    quota:str
    status:str
    schedule_cached:bool
    fare_cached:bool
    availability_cached:bool
    live_verified:bool=False


def compose_rail_leg(schedule,fare,availability,*,allow_rac=False,allow_cached_fare=False):
    if not isinstance(schedule,RailSchedule) or not isinstance(fare,FareQuote) or not isinstance(availability,AvailabilityDecision):
        raise RailLegError('Missing normalized rail inputs')
    if type(allow_rac) is not bool or type(allow_cached_fare) is not bool:
        raise RailLegError('Invalid RAC policy')
    number=schedule.train_number
    if fare.train_number!=number or availability.train_number!=number:
        raise RailLegError('Train mismatch')
    if (fare.origin,fare.destination,fare.travel_class,fare.quota)!=(availability.origin,availability.destination,availability.travel_class,availability.quota):
        raise RailLegError('Quote mismatch')
    if not availability.eligible or availability.cached:
        raise RailLegError('Availability not eligible')
    if availability.category=='RAC' and not allow_rac:
        raise RailLegError('RAC not permitted')
    if fare.cached and not allow_cached_fare:
        raise RailLegError('Fare freshness unverified')
    if type(fare.amount_inr) is not int or fare.amount_inr<=0:
        raise RailLegError('Invalid fare')
    positions={stop.code:i for i,stop in enumerate(schedule.stops)}
    a=positions.get(fare.origin)
    b=positions.get(fare.destination)
    if a is None or b is None or a>=b:
        raise RailLegError('Invalid boarding segment')
    depart_min=schedule.stops[a].departure_minute
    arrive_min=schedule.stops[b].arrival_minute
    if depart_min is None or arrive_min is None or arrive_min<=depart_min:
        raise RailLegError('Invalid segment timing')
    boarding_date=availability.travel_date
    if not isinstance(boarding_date,date) or isinstance(boarding_date,datetime):
        raise RailLegError('Invalid journey date')
    origin_date=boarding_date-timedelta(days=depart_min//1440)
    if origin_date.strftime('%a') not in schedule.running_days:
        raise RailLegError('Train not scheduled to run')
    origin_midnight=datetime.combine(origin_date,time.min)
    departure=origin_midnight+timedelta(minutes=depart_min)
    arrival=origin_midnight+timedelta(minutes=arrive_min)
    if departure.date()!=boarding_date:
        raise RailLegError('Boarding date mismatch')
    return RailLeg(number,fare.origin,fare.destination,departure,arrival,fare.amount_inr,fare.travel_class,fare.quota,availability.status,schedule.cached,fare.cached,availability.cached)
