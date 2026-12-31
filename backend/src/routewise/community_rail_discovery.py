"""Offline candidate discovery from community railway records.

This dataset is NOT live inventory. No prices, times or availability are inferred.
"""
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import json
import re

CODE=re.compile(r"^[A-Z0-9]{2,6}$")
TRAIN=re.compile(r"^[0-9]{5}$")
WEEKDAYS=('MON','TUE','WED','THU','FRI','SAT','SUN')

@dataclass(frozen=True)
class CommunityTrainCandidate:
    train_number: str
    origin_code: str
    destination_code: str
    origin_index: int
    destination_index: int
    source: str = 'COMMUNITY_RESEARCH_UNVERIFIED'
    availability_verified: bool = False
    fare_verified: bool = False

@dataclass(frozen=True)
class CommunityDiscoveryResult:
    candidates: tuple[CommunityTrainCandidate, ...]
    inspected: int
    rejected_counts: tuple[tuple[str, int], ...]
    truncated: bool
    live_verified: bool = False


def _code(value):
    return isinstance(value,str) and CODE.fullmatch(value) is not None


def _route_codes(record):
    """Return (station codes, service-day indices) only for validated ordered stops.

    journeyDay is treated as 1-based from the train's origin, per the
    community dataset convention. This is research evidence, not a timetable.
    """
    route=record.get('completeOrderedRoute')
    if not isinstance(route,list) or len(route)<2:
        return None
    codes=[]
    days=[]
    for index,stop in enumerate(route,1):
        if not isinstance(stop,dict):return None
        code=stop.get('stationCode')
        legacy=code is None and 'code' in stop
        if legacy:code=stop.get('code')
        if not _code(code):return None
        sequence=stop.get('sequence',index) if legacy else stop.get('sequence')
        day=stop.get('journeyDay',1) if legacy else stop.get('journeyDay')
        if type(sequence) is not int or sequence!=index:
            return None
        if type(day) is not int or not 1<=day<=30:
            return None
        if days and day<days[-1]:return None
        codes.append(code)
        days.append(day)
    if len(set(codes))!=len(codes) or days[0]!=1:return None
    return codes,days


def discover_community_trains(records, *, origin, destination, journey_date, max_candidates=10, max_records=100000):
    if not _code(origin) or not _code(destination) or origin==destination:
        raise ValueError('Explicit distinct station codes required')
    if not isinstance(journey_date,date) or type(journey_date) is not date:
        raise ValueError('Journey date required')
    if type(max_candidates) is not int or not 1<=max_candidates<=50:
        raise ValueError('Invalid candidate limit')
    if type(max_records) is not int or not 1<=max_records<=100000:
        raise ValueError('Invalid record limit')
    if not isinstance(records,list):raise ValueError('Community records must be an array')
    from collections import Counter
    counts=Counter()
    found=[]
    seen=set()
    inspected=0
    for record in records[:max_records]:
        inspected+=1
        if not isinstance(record,dict):
            counts['MALFORMED_RECORD']+=1;continue
        number=record.get('trainNumber')
        if not isinstance(number,str) or TRAIN.fullmatch(number) is None:
            counts['INVALID_TRAIN_NUMBER']+=1;continue
        days=record.get('runningDays')
        if not isinstance(days,dict) or any(type(days.get(day)) is not bool for day in WEEKDAYS):
            counts['UNKNOWN_RUNNING_DAYS']+=1;continue
        route_info=_route_codes(record)
        if route_info is None:
            counts['INVALID_ROUTE']+=1;continue
        codes,service_days=route_info
        if origin not in codes or destination not in codes or codes.index(origin)>=codes.index(destination):
            counts['NO_FORWARD_SEGMENT']+=1;continue
        # A through train may depart its originating station on an earlier day.
        # Compare runningDays to that service date, not the boarding date.
        from datetime import timedelta
        service_date=journey_date-timedelta(days=service_days[codes.index(origin)]-1)
        if not days[WEEKDAYS[service_date.weekday()]]:
            counts['NOT_RUNNING_ON_DATE']+=1;continue
        if number in seen:
            counts['DUPLICATE']+=1;continue
        seen.add(number)
        found.append(CommunityTrainCandidate(number,origin,destination,codes.index(origin),codes.index(destination)))
        if len(found)>=max_candidates:break
    return CommunityDiscoveryResult(tuple(found),inspected,tuple(sorted(counts.items())),
                                    len(found)>=max_candidates or len(records)>max_records)


def discover_from_file(path, *, origin, destination, journey_date, max_candidates=10, max_records=100000):
    path=Path(path)
    if path.stat().st_size>100*1024*1024:
        raise ValueError('Community dataset exceeds 100 MiB')
    with path.open(encoding='utf-8') as handle:
        records=json.load(handle)
    return discover_community_trains(records,origin=origin,destination=destination,
        journey_date=journey_date,max_candidates=max_candidates,max_records=max_records)
