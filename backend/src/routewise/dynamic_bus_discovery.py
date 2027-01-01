"""Strict, opt-in AbhiBus discovery. Provider text is untrusted."""
import json
from datetime import date
from .providers.abhibus_mcp import search_buses, get_seat_layout, quote_seats
from .providers.abhibus_quote import normalize_seat_quote
from .provider_adapters import make_bus_search
from .providers.budget import BudgetExceeded
from .providers.abhibus_markdown import parse_search as parse_markdown_search, parse_layout as parse_markdown_layout, MarkdownParseError
from .bus_identity_bridge import BusPointResolver, identify_bus_terminal  # ROUTEWISE_4F_PHASE_B_OBSERVATION

class DynamicBusError(ValueError):
    pass

def _json(response, kind):
    if not isinstance(response, dict) or response.get('source') != 'ABHIBUS_MCP' or response.get('data_mode') != 'PROVIDER_TEXT_UNVERIFIED':
        raise DynamicBusError('Unexpected MCP source')
    text = response.get('text')
    if not isinstance(text, str) or len(text.encode('utf-8')) > 100000:
        raise DynamicBusError('Invalid provider text')
    try:
        obj = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise DynamicBusError('Structured JSON required; live provider format not yet validated') from exc
    if not isinstance(obj, dict) or obj.get('schema_version') != 1 or obj.get('kind') != kind:
        raise DynamicBusError('Unsupported schema')
    return obj

def _text(obj, name, limit=256):
    val = obj.get(name)
    if not isinstance(val, str) or not 1 <= len(val) <= limit or val != val.strip():
        raise DynamicBusError('Invalid ' + name)
    return val

def parse_search(response, *, origin, destination, journey_date, limit=1):
    obj = _json(response, 'bus_search')
    if (obj.get('origin'), obj.get('destination'), obj.get('date')) != (origin, destination, journey_date.isoformat()):
        raise DynamicBusError('Search identity mismatch')
    rows = obj.get('services')
    if not isinstance(rows, list) or len(rows) > 100:
        raise DynamicBusError('Invalid service list')
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise DynamicBusError('Invalid service')
        ref = _text(row, 'bus_ref')
        boards, drops = row.get('boarding_points'), row.get('dropping_points')
        if ref in seen or not isinstance(boards, list) or not isinstance(drops, list) or not boards or not drops:
            raise DynamicBusError('Ambiguous service')
        if any(not isinstance(p, str) or not p.strip() or len(p) > 120 for p in boards + drops):
            raise DynamicBusError('Invalid stop point')
        seen.add(ref)
        result.append((ref, tuple(boards), tuple(drops)))
    return tuple(result[:limit])

def parse_layout(response, *, bus_ref, limit=1):
    obj = _json(response, 'seat_layout')
    if obj.get('bus_ref') != bus_ref:
        raise DynamicBusError('Bus reference mismatch')
    rows = obj.get('seats')
    if not isinstance(rows, list) or len(rows) > 300:
        raise DynamicBusError('Invalid seat list')
    seen = set()
    available = []
    for row in rows:
        if not isinstance(row, dict):
            raise DynamicBusError('Invalid seat')
        seat = _text(row, 'seat_id', 16)
        if seat in seen or type(row.get('available')) is not bool:
            raise DynamicBusError('Ambiguous seat availability')
        seen.add(seat)
        if row['available']:
            available.append(seat)
    return tuple(sorted(available)[:limit])

def make_dynamic_bus_search(*, guard, point_mappings, max_operations=3,
                            search_call=search_buses, layout_call=get_seat_layout,
                            quote_call=quote_seats, terminal_resolver=None, terminal_observer=None):
    if type(max_operations) is not int or not 1 <= max_operations <= 10:
        raise ValueError('Invalid operation limit')
    if guard.persistent_ledger is None or 'bus' not in guard.persistent_providers:
        raise ValueError('Persistent bus guard required')
    if terminal_resolver is not None and not isinstance(terminal_resolver, BusPointResolver):
        raise ValueError('BusPointResolver required')
    if terminal_observer is not None and not callable(terminal_observer):
        raise ValueError('Callable terminal observer required')
    reviewed = {(city.casefold(), point.casefold()) for city, point in point_mappings}
    if not reviewed:
        raise ValueError('Reviewed point mapping required')
    if terminal_resolver is not None:
        for city, point in point_mappings:
            if identify_bus_terminal(terminal_resolver, city, point).status != 'REVIEWED':
                raise ValueError('Terminal resolver disagrees with reviewed mappings')
    def lookup(*, origin, destination, journey_date):
        if type(journey_date) is not date:
            raise DynamicBusError('Date required')
        search_id = guard._request_search_id.get() or guard.search_id
        if not search_id:
            raise DynamicBusError('Missing guarded search ID')
        # The outer ProviderGuard reserves the initial search call.
        used = 1
        def additional(func, *args):
            nonlocal used
            if used >= max_operations:
                raise BudgetExceeded('Bus MCP operation budget exhausted')
            guard.persistent_ledger.reserve(search_id, 1, provider='bus')
            used += 1
            return func(*args)

        response = search_call(origin, destination, journey_date)
        if not isinstance(response, dict) or response.get('source') != 'ABHIBUS_MCP' or response.get('data_mode') != 'PROVIDER_TEXT_UNVERIFIED':
            raise DynamicBusError('Unexpected MCP source')
        raw = response.get('text')
        if not isinstance(raw, str) or len(raw.encode('utf-8')) > 100000:
            raise DynamicBusError('Invalid search text')

        # Preserve the existing schema-v1 JSON path for offline compatibility.
        if raw.lstrip().startswith('{'):
            candidates = parse_search(response, origin=origin, destination=destination, journey_date=journey_date)
            quotes = []
            for ref, boards, drops in candidates:
                board = next((p for p in boards if (origin.casefold(), p.casefold()) in reviewed), None)
                drop = next((p for p in drops if (destination.casefold(), p.casefold()) in reviewed), None)
                if board is None or drop is None:
                    continue
                layout = additional(layout_call, ref)
                for seat in parse_layout(layout, bus_ref=ref):
                    quote_response = additional(quote_call, ref, [seat], board, drop)
                    quote = normalize_seat_quote(quote_response, expected_bus_ref=ref,
                        expected_seat=seat, expected_boarding=board, expected_dropping=drop)
                    if quote.travel_date != journey_date:
                        raise DynamicBusError('Quote date mismatch')
                    quotes.append(quote)
            return tuple(quotes)

        # Live AbhiBus returns Markdown. Advertised fares are ONLY shortlist hints.
        try:
            options = parse_markdown_search(raw, max_options=10)
        except MarkdownParseError as exc:
            raise DynamicBusError('Invalid Markdown search inventory') from exc
        # Stable, bounded ordering; NEVER treat advertised fare as a quote.
        options = sorted(options, key=lambda x: (x.advertised_fare_paise, x.number))
        quotes = []
        for option in options:
            # One layout plus one quote must fit the remaining operation budget.
            # Do not spend a layout credit if no quote credit could remain.
            if max_operations - used < 2:
                break
            layout_response = additional(layout_call, option.bus_ref)
            if not isinstance(layout_response, dict) or layout_response.get('source') != 'ABHIBUS_MCP' or layout_response.get('data_mode') != 'PROVIDER_TEXT_UNVERIFIED':
                raise DynamicBusError('Unexpected layout source')
            layout_text = layout_response.get('text')
            if not isinstance(layout_text, str) or len(layout_text.encode('utf-8')) > 100000:
                raise DynamicBusError('Invalid layout text')
            try:
                layout = parse_markdown_layout(layout_text)
            except MarkdownParseError as exc:
                raise DynamicBusError('Invalid Markdown seat layout') from exc

            def approved(city, points):
                matches = []
                for point in points:
                    complete = point.label + ' (' + point.address + ')'
                    if terminal_resolver is not None:
                        identity = identify_bus_terminal(terminal_resolver, city, complete)
                        if terminal_observer is not None:
                            terminal_observer(identity)
                        is_reviewed = identity.status == 'REVIEWED'
                    else:
                        # Legacy offline callers without a registry retain exact matching.
                        is_reviewed = (city.casefold(), complete.casefold()) in reviewed
                    if is_reviewed:
                        matches.append(point)
                return matches
            boards = approved(origin, layout.boarding)
            drops = approved(destination, layout.dropping)
            if len(boards) != 1 or len(drops) != 1:
                continue  # No quote call and no fabricated terminal identity.
            board, drop = boards[0].label, drops[0].label
            seat = layout.seats[0].seat_id  # lowest displayed seat fare, NOT a final quote
            quote_response = additional(quote_call, option.bus_ref, [seat], board, drop)
            quote = normalize_seat_quote(quote_response, expected_bus_ref=option.bus_ref,
                expected_seat=seat, expected_boarding=board, expected_dropping=drop)
            if quote.travel_date != journey_date:
                raise DynamicBusError('Quote date mismatch')
            from dataclasses import replace as _replace
            quotes.append(_replace(quote,
                boarding_point=boards[0].label + ' (' + boards[0].address + ')',
                dropping_point=drops[0].label + ' (' + drops[0].address + ')'))
        # All prices below are validated seat quotations, not search-level fares.
        return tuple(sorted(quotes, key=lambda q: (q.fare_paise, q.bus_ref, q.seat)))
    return make_bus_search(lookup)
