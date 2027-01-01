from routewise.core.config import get_settings
"""India-only Kiwi MCP read-only direct-flight adapter.

Flight availability is NOT confirmed and no booking is attempted.
Live calls require ROUTEWISE_LIVE_FLIGHT_ENABLED=1; injected transport is for tests.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
import json
import os
import re
import subprocess
from ..multimodal import Mode
from ..option_previews import OptionPreview

ENDPOINT = 'https://mcp.kiwi.com'
IST = ZoneInfo('Asia/Kolkata')
# Explicitly supported Indian airports; extend only after validating airport metadata.
INDIAN_AIRPORTS = frozenset(('BLR','DEL','BOM','HYD','MAA','CCU','AMD','PNQ','GOI','GOX','COK','TRV','JAI','LKO','PAT','BBI','IXC','GAU','IXB','SXR','IXJ','ATQ','VNS','IDR','NAG','VTZ','VGA','TIR','IXM','CJB','IXE','TRZ','RPR','IXR','DED','IXU','BDQ','BHO','STV','IXD','UDR','IXZ','IXL','JDH','JSA','IXA','IXS','IMF','DIB','IXP','IXG','HBX','KLH','IXY','IXB'))

class KiwiError(ValueError):
    pass

class FlightLiveDisabled(RuntimeError):
    pass


def _iata(code):
    if not isinstance(code, str) or code.strip().upper() not in INDIAN_AIRPORTS:
        raise KiwiError('Unsupported Indian airport code')
    return code.strip().upper()


def _time(value):
    if not isinstance(value, str):
        raise KiwiError('Missing flight time')
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise KiwiError('Invalid flight time') from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    elif dt.utcoffset() != IST.utcoffset(dt):
        # Offset-bearing times must be normalized to IST for Indian domestic airports.
        dt = dt.astimezone(IST)
    return dt


def _paise(value):
    if isinstance(value, bool) or not isinstance(value, (int,float,str,Decimal)):
        raise KiwiError('Invalid price')
    try:
        amount = Decimal(str(value)) * 100
    except InvalidOperation as exc:
        raise KiwiError('Invalid price') from exc
    if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
        raise KiwiError('Invalid INR paise precision')
    return int(amount)


def normalize_flights(payload, *, origin, destination, journey_date, observed_at=None):
    """Normalize only one-way, nonstop, one-segment Indian flights.

    Rejects malformed offers individually; never uses untrusted text or booking links.
    """
    origin, destination = _iata(origin), _iata(destination)
    if origin == destination:
        raise KiwiError('Identical airports')
    if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
        raise KiwiError('Invalid journey date')
    if not isinstance(payload, dict) or payload.get('currency') != 'INR' or payload.get('error'):
        raise KiwiError('Invalid provider result or currency')
    items = payload.get('itineraries')
    if not isinstance(items, list) or len(items) > 100:
        raise KiwiError('Invalid itineraries')
    now = observed_at if observed_at is not None else datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise KiwiError('Timezone-aware observation required')
    output = []
    for item in items:
        try:
            if not isinstance(item, dict) or item.get('tripType') != 'oneway' or item.get('inbound') is not None:
                continue
            out = item['outbound']
            if not isinstance(out, dict) or out.get('stops') != 0 or out.get('route') != [origin,destination]:
                continue
            segments = out.get('segments')
            if not isinstance(segments, list) or len(segments) != 1:
                continue
            seg = segments[0]
            if not isinstance(seg, dict) or _iata(seg.get('from')) != origin or _iata(seg.get('to')) != destination:
                continue
            if seg.get('fromCountry') != 'India' or seg.get('toCountry') != 'India':
                continue
            dep, arr = _time(seg.get('departureTime')), _time(seg.get('arrivalTime'))
            if dep.date() != journey_date or arr <= dep or arr - dep > timedelta(hours=12):
                continue
            if _time(out.get('departureTime')) != dep or _time(out.get('arrivalTime')) != arr:
                continue
            if type(seg.get('durationSeconds')) is not int or abs((arr-dep).total_seconds()-seg['durationSeconds']) > 60:
                continue
            if not isinstance(seg.get('flightNumber'), str) or not re.fullmatch(r'[A-Z0-9]{2,3}\s?\d{1,5}[A-Z]?',seg['flightNumber']):
                continue
            output.append(OptionPreview(
                mode=Mode.FLIGHT, provider='KIWI_MCP', service_id=seg['flightNumber'],
                origin_stop=origin, destination_stop=destination, departure=dep, arrival=arr,
                fare_paise=_paise(item['price']), observed_at=now,
                availability_status='UNCONFIRMED', data_mode='PROVIDER_QUOTE',
                verified=False, booking_guaranteed=False))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return sorted(output, key=lambda x: (x.fare_paise,x.departure))


def parse_mcp_response(raw):
    if isinstance(raw, bytes):
        if len(raw) > 2_000_000:
            raise KiwiError('Provider response too large')
        raw = raw.decode('utf-8')
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > 2_000_000:
        raise KiwiError('Invalid provider response')
    lines = [x[5:].strip() for x in raw.splitlines() if x.startswith('data:')]
    try:
        message = json.loads(lines[-1] if lines else raw)
        if not isinstance(message, dict) or 'error' in message:
            raise KiwiError('MCP error')
        result = message['result']
        if not isinstance(result, dict) or result.get('isError'):
            raise KiwiError('MCP tool error')
        structured = result['structuredContent']
        if not isinstance(structured, dict):
            raise KiwiError('Structured result required')
        return structured
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise KiwiError('Invalid structured MCP response') from exc


def _curl_transport(body):
    try:
        proc = subprocess.run(['curl','--fail-with-body','--max-time','30','-sS','-X','POST',ENDPOINT,
            '-H','Content-Type: application/json', '-H','Accept: application/json, text/event-stream',
            '--data-binary','@-'], input=body, capture_output=True, timeout=35, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise KiwiError('Flight provider connection failed') from exc
    if proc.returncode != 0:
        raise KiwiError('Flight provider HTTP failure')
    if len(proc.stdout) > 2_000_000:
        raise KiwiError('Provider response too large')
    return proc.stdout


def search_direct_flights(*, origin, destination, journey_date, transport=None):
    """One bounded read-only search; never exposes arbitrary MCP tool calls."""
    origin, destination = _iata(origin), _iata(destination)
    if origin == destination:
        raise KiwiError('Identical airports')
    if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
        raise KiwiError('Date required')
    if transport is None and not get_settings().routewise_live_flight_enabled:
        raise FlightLiveDisabled('Set ROUTEWISE_LIVE_FLIGHT_ENABLED=1 locally for a read-only search')
    body = json.dumps({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{
        'name':'search-flight','arguments':{'flyFrom':origin,'flyTo':destination,
        'departureDate':journey_date.strftime('%d/%m/%Y'), 'adults':1,'children':0,'infants':0,
        'cabinClass':'M','currency':'INR','locale':'en','max_sector_stopovers':0,
        'allow_self_transfer':False,'allow_diff_airport_connection':False,'sort':'price'}}}).encode()
    raw = (transport or _curl_transport)(body)
    observed = datetime.now(timezone.utc)
    structured = parse_mcp_response(raw)
    return normalize_flights(structured, origin=origin, destination=destination,
                             journey_date=journey_date, observed_at=observed)
