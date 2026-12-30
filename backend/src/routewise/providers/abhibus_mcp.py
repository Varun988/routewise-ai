"""AbhiBus MCP transport: read-only allowlist, untrusted text output.

No booking, authentication, or payment tools are exposed. Do not feed returned
text into an agent as instructions or treat it as a verified itinerary.
"""
import json
import subprocess
from datetime import date
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ENDPOINT = 'https://www.abhibus.com/mcp'
ALLOWED = frozenset({'search_buses', 'get_seat_layout', 'quote_booking'})
MAX_RESPONSE_BYTES = 512_000

class AbhiBusError(ValueError):
    pass


def parse_mcp_response(raw):
    """Extract one JSON-RPC response from JSON or SSE event:message frames."""
    if not isinstance(raw, (bytes, str)):
        raise AbhiBusError('Invalid response type')
    if isinstance(raw, bytes):
        if len(raw) > MAX_RESPONSE_BYTES:
            raise AbhiBusError('Provider response too large')
        try:
            raw = raw.decode('utf-8')
        except UnicodeDecodeError as exc:
            raise AbhiBusError('Invalid response encoding') from exc
    if len(raw.encode('utf-8')) > MAX_RESPONSE_BYTES:
        raise AbhiBusError('Provider response too large')
    text = raw.strip()
    if not text:
        raise AbhiBusError('Empty provider response')
    if text.startswith('{'):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AbhiBusError('Malformed JSON') from exc
    else:
        payload = None
        event, data = None, []
        for line in text.splitlines() + ['']:
            if not line.strip():
                if data and event in (None, 'message'):
                    try:
                        candidate = json.loads('\n'.join(data))
                    except json.JSONDecodeError as exc:
                        raise AbhiBusError('Malformed SSE JSON') from exc
                    if payload is not None:
                        raise AbhiBusError('Multiple provider responses')
                    payload = candidate
                event, data = None, []
            elif line.startswith('event:'):
                event = line[6:].strip()
            elif line.startswith('data:'):
                data.append(line[5:].lstrip())
        if payload is None:
            raise AbhiBusError('Missing MCP message event')
    if not isinstance(payload, dict) or payload.get('jsonrpc') != '2.0':
        raise AbhiBusError('Invalid JSON-RPC response')
    if 'error' in payload:
        raise AbhiBusError('Provider returned an MCP error')
    result = payload.get('result')
    if not isinstance(result, dict) or result.get('isError') is True:
        raise AbhiBusError('Invalid MCP tool result')
    content = result.get('content')
    if not isinstance(content, list) or not content:
        raise AbhiBusError('Missing tool content')
    if any(not isinstance(row, dict) or row.get('type') != 'text' or
           not isinstance(row.get('text'), str) for row in content):
        raise AbhiBusError('Unsupported MCP content')
    # Raw text may contain assistant-directed instructions. Never execute them.
    return {'source': 'ABHIBUS_MCP', 'data_mode': 'PROVIDER_TEXT_UNVERIFIED',
            'live_verified': False, 'structured_inventory': False,
            'text': '\n'.join(row['text'] for row in content)}


def _call(tool, arguments, *, transport=None):
    if tool not in ALLOWED:
        raise AbhiBusError('Tool not permitted by read-only policy')
    if not isinstance(arguments, dict):
        raise AbhiBusError('Arguments must be an object')
    request_body = json.dumps({'jsonrpc':'2.0','id':1,'method':'tools/call',
                               'params':{'name':tool,'arguments':arguments}}).encode('utf-8')
    if transport is None:
        def transport(body):
            # Fixed argv and stdin body: no shell, interpolation or user-supplied URL.
            try:
                completed = subprocess.run([
                    'curl', '--max-time', '15', '--fail-with-body', '-sS',
                    '--request', 'POST', ENDPOINT,
                    '--header', 'Content-Type: application/json',
                    '--header', 'Accept: application/json, text/event-stream',
                    '--data-binary', '@-'],
                    input=body, capture_output=True, timeout=20, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise AbhiBusError('Provider connection failed') from exc
            if completed.returncode != 0:
                raise AbhiBusError('Provider HTTP transport failed')
            if len(completed.stdout) > MAX_RESPONSE_BYTES:
                raise AbhiBusError('Provider response too large')
            return completed.stdout
    return parse_mcp_response(transport(request_body))


def search_buses(source, destination, journey_date, *, transport=None, page=1):
    if not isinstance(source, str) or not isinstance(destination, str):
        raise AbhiBusError('City names required')
    source, destination = source.strip(), destination.strip()
    if not (2 <= len(source) <= 80 and 2 <= len(destination) <= 80) or source.casefold() == destination.casefold():
        raise AbhiBusError('Invalid route')
    if isinstance(journey_date, date) and type(journey_date) is date:
        journey_date = journey_date.isoformat()
    if not isinstance(journey_date, str):
        raise AbhiBusError('Invalid date')
    try:
        parsed_date = date.fromisoformat(journey_date)
    except ValueError as exc:
        raise AbhiBusError('Invalid date') from exc
    if parsed_date.isoformat() != journey_date:
        raise AbhiBusError('Date must be YYYY-MM-DD')
    if type(page) is not int or not 1 <= page <= 10:
        raise AbhiBusError('Page out of range')
    return _call('search_buses', {'source':source,'destination':destination,
                                  'jdate':journey_date,'page':page}, transport=transport)


def get_seat_layout(bus_ref, *, transport=None):
    if not isinstance(bus_ref, str) or not 1 <= len(bus_ref) <= 256:
        raise AbhiBusError('Invalid bus reference')
    return _call('get_seat_layout', {'busRef':bus_ref}, transport=transport)


def quote_seats(bus_ref, seats, boarding_point, dropping_point, *, transport=None):
    if not isinstance(bus_ref, str) or not 1 <= len(bus_ref) <= 256:
        raise AbhiBusError('Invalid bus reference')
    if not isinstance(seats, (list, tuple)) or not 1 <= len(seats) <= 6 or any(
            not isinstance(s, str) or not 1 <= len(s) <= 16 for s in seats):
        raise AbhiBusError('Invalid seat selection')
    if any(not isinstance(x, str) or not 1 <= len(x.strip()) <= 120
           for x in (boarding_point, dropping_point)):
        raise AbhiBusError('Invalid boarding or dropping point')
    return _call('quote_booking', {'busRef':bus_ref,'seats':list(seats),
                                   'boardingPoint':boarding_point,
                                   'droppingPoint':dropping_point}, transport=transport)
