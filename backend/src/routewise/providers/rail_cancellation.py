"""Fail-closed cancellation assessment using a fresh provider daily snapshot.

The requested service_date must be the train's origin-service date, which
may differ from the boarding date for overnight services.
"""
from dataclasses import dataclass
from datetime import date,datetime,timezone,timedelta
import re

TRAIN=re.compile(r'^[0-9]{5}$')
CODE=re.compile(r'^[A-Z0-9]{2,6}$')

@dataclass(frozen=True)
class CancellationDecision:
    permitted:bool
    reason:str


def _parse_date(text):
    if not isinstance(text,str):raise ValueError('date missing')
    return date.fromisoformat(text)


def check_cancellation(payload,*,train_number,service_date,boarding,destination,station_codes,now=None,max_age_minutes=30):
    """Allow only if fresh, complete daily snapshot proves segment unaffected."""
    blocked=lambda reason:CancellationDecision(False,reason)
    if not isinstance(train_number,str) or not TRAIN.fullmatch(train_number):return blocked('invalid train')
    if not isinstance(boarding,str) or not CODE.fullmatch(boarding):return blocked('invalid boarding')
    if not isinstance(destination,str) or not CODE.fullmatch(destination):return blocked('invalid destination')
    if not isinstance(station_codes,(tuple,list)) or len(station_codes)<2 or any(not isinstance(x,str) or not CODE.fullmatch(x) for x in station_codes) or len(set(station_codes))!=len(station_codes):return blocked('invalid schedule')
    try:
        a=station_codes.index(boarding);b=station_codes.index(destination)
    except ValueError:return blocked('station absent')
    if a>=b:return blocked('invalid segment')
    if isinstance(service_date,str):
        try:service_date=_parse_date(service_date)
        except ValueError:return blocked('invalid service date')
    if type(service_date) is not date:return blocked('invalid service date')
    if not isinstance(payload,dict) or payload.get('success') is not True:return blocked('invalid response')
    if payload.get('isArchivedFallback') is not False:return blocked('archived or unknown source')
    if payload.get('dateISO')!=service_date.isoformat():return blocked('wrong snapshot date')
    now=now or datetime.now(timezone.utc)
    if not isinstance(now,datetime) or now.tzinfo is None:return blocked('invalid current time')
    if type(max_age_minutes) is not int or not 1<=max_age_minutes<=120:return blocked('invalid freshness policy')
    try:
        stamp=datetime.fromisoformat(payload['syncedAt'].replace('Z','+00:00'))
    except (KeyError,AttributeError,ValueError):return blocked('missing sync timestamp')
    if stamp.tzinfo is None:return blocked('timestamp missing timezone')
    age=now-stamp
    if age < -timedelta(minutes=5) or age > timedelta(minutes=max_age_minutes):return blocked('stale cancellation snapshot')
    rows=payload.get('trains')
    if not isinstance(rows,list):return blocked('missing cancellation list')
    for row in rows:
        if not isinstance(row,dict):return blocked('invalid cancellation row')
        if row.get('trainNumber')!=train_number:continue
        if row.get('startDate')!=service_date.strftime('%d-%m-%Y'):
            return blocked('train cancellation date ambiguous')
        kind=row.get('cancellationType')
        if kind=='FULLY_CANCELLED' and row.get('isPartial') is False:
            return blocked('fully cancelled')
        if kind!='PARTIALLY_CANCELLED' or row.get('isPartial') is not True:
            return blocked('unknown cancellation type')
        x=row.get('cancelledFromStation');y=row.get('cancelledToStation')
        if x not in station_codes or y not in station_codes:
            return blocked('unknown cancelled segment')
        c=station_codes.index(x);d=station_codes.index(y)
        if c>=d:return blocked('invalid cancelled segment')
        # Conservative inclusive boundary intersection.
        if a<=d and b>=c:return blocked('segment overlaps cancellation')
    return CancellationDecision(True,'no affecting cancellation in fresh snapshot')
