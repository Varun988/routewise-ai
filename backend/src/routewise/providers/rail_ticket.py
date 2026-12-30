"""Fail-closed fare and date-specific ticket availability normalization.

This module does not fetch data and cannot establish provider data freshness.
"""
from dataclasses import dataclass
from datetime import date,datetime
import re

TRAIN=re.compile(r'^[0-9]{5}$')
STATION=re.compile(r'^[A-Z0-9]{2,6}$')
CLASS=re.compile(r'^[A-Z0-9]{1,4}$')
QUOTA=re.compile(r'^[A-Z0-9]{1,4}$')
AVAILABLE=re.compile(r'^AVAILABLE[- /]0*([1-9][0-9]*)$',re.I)
RAC=re.compile(r'^(?:RAC)[ /-]*[0-9]+(?:/RAC[0-9]+)?$',re.I)

class TicketDataError(ValueError):
    pass

@dataclass(frozen=True)
class FareQuote:
    train_number:str
    origin:str
    destination:str
    quota:str
    travel_class:str
    amount_inr:int
    cached:bool

@dataclass(frozen=True)
class AvailabilityDecision:
    train_number:str
    origin:str
    destination:str
    travel_date:date
    travel_class:str
    quota:str
    status:str
    category:str
    eligible:bool
    cached:bool


def _id(value,pattern,label):
    if not isinstance(value,str) or not pattern.fullmatch(value):
        raise TicketDataError('Invalid '+label)
    return value


def _identity(payload,train,origin,destination,travel_class,quota):
    if not isinstance(payload,dict) or payload.get('success') is not True:
        raise TicketDataError('Provider response unsuccessful')
    _id(train,TRAIN,'train');_id(origin,STATION,'origin')
    _id(destination,STATION,'destination')
    _id(travel_class,CLASS,'class');_id(quota,QUOTA,'quota')
    if origin==destination or any(payload.get(key)!=value for key,value in (
        ('trainNumber',train),('from',origin),('to',destination),('quota',quota))):
        raise TicketDataError('Provider identity mismatch')


def normalize_fare(payload,*,train,origin,destination,travel_class,quota='GN'):
    _identity(payload,train,origin,destination,travel_class,quota)
    fares=payload.get('fares')
    if not isinstance(fares,list) or not fares:
        raise TicketDataError('Fares missing')
    selected=[]
    seen=set()
    for row in fares:
        if not isinstance(row,dict):
            raise TicketDataError('Invalid fare entry')
        code=_id(row.get('class'),CLASS,'fare class')
        if code in seen:
            raise TicketDataError('Duplicate fare class')
        seen.add(code)
        amount=row.get('totalFare')
        if type(amount) is not int or amount<=0:
            raise TicketDataError('Invalid fare amount')
        if code==travel_class:
            selected.append(amount)
    if len(selected)!=1:
        raise TicketDataError('Requested class not quoted')
    return FareQuote(train,origin,destination,quota,travel_class,selected[0],payload.get('_cached') is True)


def normalize_availability(payload,*,train,origin,destination,travel_date,travel_class,quota='GN',allow_rac=False):
    _identity(payload,train,origin,destination,travel_class,quota)
    if payload.get('class')!=travel_class:
        raise TicketDataError('Provider class mismatch')
    if type(allow_rac) is not bool:
        raise TicketDataError('Invalid RAC policy')
    if isinstance(travel_date,str):
        try:travel_date=date.fromisoformat(travel_date)
        except ValueError:raise TicketDataError('Invalid travel date') from None
    if not isinstance(travel_date,date) or isinstance(travel_date,datetime):
        raise TicketDataError('Invalid travel date')
    try:requested=date.fromisoformat(payload['date'][6:]+'-'+payload['date'][3:5]+'-'+payload['date'][:2])
    except (KeyError,TypeError,ValueError,IndexError):
        raise TicketDataError('Invalid provider date') from None
    if requested!=travel_date:
        raise TicketDataError('Requested date mismatch')
    rows=payload.get('availability')
    if not isinstance(rows,list):
        raise TicketDataError('Availability missing')
    matches=[row for row in rows if isinstance(row,dict) and row.get('date')==travel_date.isoformat()]
    if len(matches)!=1:
        raise TicketDataError('No unique exact-date availability')
    row=matches[0]
    category=row.get('type')
    status=row.get('status')
    if not isinstance(category,str) or not isinstance(status,str) or not status:
        raise TicketDataError('Invalid availability status')
    # A positive status is accepted only when both fields agree.
    if category=='AVAILABLE':
        eligible=AVAILABLE.fullmatch(status) is not None
    elif category=='RAC':
        eligible=allow_rac and RAC.fullmatch(status) is not None
    else:
        eligible=False
    # Cached availability cannot establish current bookability.
    cached=payload.get('_cached') is True
    eligible=eligible and not cached
    return AvailabilityDecision(train,origin,destination,travel_date,travel_class,quota,status,category,eligible,cached)
