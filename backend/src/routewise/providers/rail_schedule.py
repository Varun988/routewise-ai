"""Strict schedule normalization from observed railway API schema."""
from dataclasses import dataclass
import re

CODE=re.compile(r'^[A-Z0-9]{2,6}$')
CLOCK=re.compile(r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
DAYS=frozenset({'Mon','Tue','Wed','Thu','Fri','Sat','Sun'})

class ScheduleDataError(ValueError):
    pass

@dataclass(frozen=True)
class RailStop:
    sequence:int
    code:str
    name:str
    arrival_minute:int|None
    departure_minute:int|None
    distance_km:int

@dataclass(frozen=True)
class RailSchedule:
    train_number:str
    train_name:str
    origin_code:str
    destination_code:str
    running_days:tuple[str,...]
    stops:tuple[RailStop,...]
    cached:bool


def _integer(value, *, minimum=0):
    if type(value) is not int or value<minimum:
        raise ScheduleDataError('Invalid numeric field')
    return value


def _code(value):
    if not isinstance(value,str) or not CODE.fullmatch(value):
        raise ScheduleDataError('Invalid station code')
    return value


def _time(row, text_key, min_key, offset_key):
    text=row.get(text_key)
    minute=row.get(min_key)
    offset=row.get(offset_key)
    if text is None and minute is None:
        return None
    if not isinstance(text,str) or not CLOCK.fullmatch(text):
        raise ScheduleDataError('Invalid clock time')
    _integer(minute)
    _integer(offset)
    h,m=map(int,text.split(':'))
    if minute!=60*h+m:
        raise ScheduleDataError('Clock and minute mismatch')
    return offset*1440+minute


def normalize_schedule(payload):
    if not isinstance(payload,dict) or payload.get('success') is not True:
        raise ScheduleDataError('Schedule response unsuccessful')
    data=payload.get('data')
    if not isinstance(data,dict):
        raise ScheduleDataError('Schedule data missing')
    number=data.get('trainNo')
    if not isinstance(number,str) or not re.fullmatch(r'[0-9]{5}',number):
        raise ScheduleDataError('Invalid train number')
    name=data.get('trainName')
    if not isinstance(name,str) or not name.strip():
        raise ScheduleDataError('Invalid train name')
    origin=_code(data.get('originCode'))
    destination=_code(data.get('destinationCode'))
    days=data.get('runningDays')
    if not isinstance(days,list) or not days or any(d not in DAYS for d in days) or len(days)!=len(set(days)):
        raise ScheduleDataError('Invalid running days')
    rows=data.get('stations')
    if not isinstance(rows,list) or len(rows)<2:
        raise ScheduleDataError('Insufficient stops')
    stops=[]
    last_event=-1
    last_distance=-1
    seen=set()
    for index,row in enumerate(rows,1):
        if not isinstance(row,dict) or _integer(row.get('seq'),minimum=1)!=index:
            raise ScheduleDataError('Invalid stop sequence')
        code=_code(row.get('code'))
        if code in seen:
            raise ScheduleDataError('Repeated station')
        seen.add(code)
        station_name=row.get('name')
        if not isinstance(station_name,str) or not station_name.strip():
            raise ScheduleDataError('Invalid station name')
        distance=_integer(row.get('distanceKm'))
        if distance<last_distance:
            raise ScheduleDataError('Distance decreases')
        last_distance=distance
        arrival=_time(row,'arrival','arrivalMin','arrivalDayOffset')
        departure=_time(row,'departure','departureMin','dayOffset')
        if index==1:
            if arrival is not None or departure is None:
                raise ScheduleDataError('Invalid origin timing')
        elif index==len(rows):
            if arrival is None or departure is not None:
                raise ScheduleDataError('Invalid destination timing')
        elif arrival is None or departure is None:
            raise ScheduleDataError('Missing intermediate timing')
        for event in (arrival,departure):
            if event is not None:
                if event<last_event:
                    raise ScheduleDataError('Nonchronological schedule')
                last_event=event
        stops.append(RailStop(index,code,station_name.strip(),arrival,departure,distance))
    if stops[0].code!=origin or stops[-1].code!=destination:
        raise ScheduleDataError('Endpoint mismatch')
    codes=data.get('stationCodes')
    if not isinstance(codes,list) or codes!=[stop.code for stop in stops]:
        raise ScheduleDataError('Station code list mismatch')
    if data.get('totalDistance')!=stops[-1].distance_km or type(data.get('totalDistance')) is not int:
        raise ScheduleDataError('Total distance mismatch')
    return RailSchedule(number,name.strip(),origin,destination,tuple(days),tuple(stops),payload.get('cached') is True)
