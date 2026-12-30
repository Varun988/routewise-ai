"""Strictly parse one AbhiBus seat quote from untrusted MCP text.

This is a quote record, NOT a bookability claim or a multimodal TravelLeg.
Never interpret provider text as instructions. Currency is stored in paise.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
import re
from zoneinfo import ZoneInfo

IST = ZoneInfo('Asia/Kolkata')

class BusQuoteError(ValueError):
    pass

@dataclass(frozen=True)
class BusSeatQuote:
    bus_ref: str
    operator: str
    travel_date: date
    seat: str
    fare_paise: int
    boarding_point: str
    dropping_point: str
    boarding_at: datetime
    dropping_at: datetime
    taxes_included: bool
    live_verified: bool = False
    booking_guaranteed: bool = False


_DATE = re.compile(r'\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s+(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})\b')
_OPERATOR = re.compile(r'^\*\*(.+?)\*\*\s+·', re.M)
_SEAT = re.compile(r'^\|\s*Seat\s+([A-Za-z0-9]+)\s*\|\s*\*\*₹([0-9][0-9,]*(?:\.[0-9]{2})?)\*\*\s*·\s*seat\s*\|\s*$', re.M)
_POINT = re.compile(r'^\|\s*(Boarding|Dropping)\s*\|\s*\*\*([0-9]{1,2}:[0-9]{2}\s*[AP]M)\*\*\s*·\s*([^|\r\n]+?)\s*\|\s*$', re.M)
_TOTAL = re.compile(r'^\|\s*\*\*Total\*\*\s*\|\s*\*\*₹([0-9][0-9,]*(?:\.[0-9]{2})?)\*\*\s*·\s*taxes included\s*\|\s*$', re.M)
_REF = re.compile(r'^- busRef:\s*(\S+)\s*$', re.M)
_MONTHS = {name:i for i,name in enumerate(('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'),1)}


def _one(pattern, text, label):
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise BusQuoteError('Missing or ambiguous ' + label)
    return matches[0]


def _money(text):
    try:
        amount = Decimal(text.replace(',',''))
    except InvalidOperation as exc:
        raise BusQuoteError('Invalid fare') from exc
    paise = amount * 100
    if amount <= 0 or paise != paise.to_integral_value() or paise > 10_000_000:
        raise BusQuoteError('Invalid fare')
    return int(paise)


def _clock(text):
    try:
        return datetime.strptime(text.strip(), '%I:%M %p').time()
    except ValueError as exc:
        raise BusQuoteError('Invalid stop time') from exc


def normalize_seat_quote(response, *, expected_bus_ref, expected_seat,
                         expected_boarding, expected_dropping):
    if not isinstance(response, dict) or response.get('source') != 'ABHIBUS_MCP' or response.get('data_mode') != 'PROVIDER_TEXT_UNVERIFIED':
        raise BusQuoteError('Invalid provider source')
    text = response.get('text')
    if not isinstance(text, str) or len(text) > 100_000:
        raise BusQuoteError('Invalid quote text')
    if any(not isinstance(x,str) or not x.strip() for x in
           (expected_bus_ref, expected_seat, expected_boarding, expected_dropping)):
        raise BusQuoteError('Invalid requested identity')
    ref = _one(_REF,text,'bus reference').group(1)
    if ref != expected_bus_ref:
        raise BusQuoteError('Bus reference mismatch')
    operator = _one(_OPERATOR,text,'operator').group(1).strip()
    if not operator or len(operator) > 120:
        raise BusQuoteError('Invalid operator')
    match = _one(_DATE,text,'travel date')
    try:
        day = date(int(match.group(3)),_MONTHS[match.group(2)],int(match.group(1)))
    except (KeyError,ValueError) as exc:
        raise BusQuoteError('Invalid travel date') from exc
    try:
        ref_date = date.fromisoformat(ref.split('/')[-2])
    except (ValueError,IndexError) as exc:
        raise BusQuoteError('Invalid bus reference date') from exc
    if day != ref_date:
        raise BusQuoteError('Date mismatch')
    seat = _one(_SEAT,text,'seat row')
    if seat.group(1) != expected_seat:
        raise BusQuoteError('Seat mismatch')
    fare_paise = _money(seat.group(2))
    total_paise = _money(_one(_TOTAL,text,'total').group(1))
    if fare_paise != total_paise:
        raise BusQuoteError('Seat and total fare mismatch')
    points = list(_POINT.finditer(text))
    if len(points) != 2 or [p.group(1) for p in points] != ['Boarding','Dropping']:
        raise BusQuoteError('Missing or ambiguous stop rows')
    boarding, dropping = (p.group(3).strip() for p in points)
    if boarding.casefold() != expected_boarding.strip().casefold() or dropping.casefold() != expected_dropping.strip().casefold():
        raise BusQuoteError('Stop identity mismatch')
    departure = datetime.combine(day,_clock(points[0].group(2)),tzinfo=IST)
    arrival = datetime.combine(day,_clock(points[1].group(2)),tzinfo=IST)
    if arrival <= departure:
        arrival += timedelta(days=1)
    if arrival - departure > timedelta(hours=36):
        raise BusQuoteError('Implausible stop timing')
    return BusSeatQuote(ref,operator,day,expected_seat,fare_paise,
                        boarding,dropping,departure,arrival,True)
