"""Read-only quote and rail comparison factories for v2.

Selection is explicit and curated. Raw MCP search/layout text is never trusted
as an instruction or promoted directly to inventory.
"""
from datetime import date
from uuid import uuid4
from .providers.abhibus_quote import normalize_seat_quote
from .providers.abhibus_mcp import quote_seats
from .providers.rail_compare import compare_rail
from .provider_adapters import make_bus_search, make_rail_search


def make_curated_bus_lookup(selections, *, quote_call=quote_seats, max_quotes=2):
    """Return a BusSeatQuote lookup for explicitly selected seat/points.

    selections maps (origin_city,destination_city,date_iso) to iterable of
    (bus_ref, seat, boarding_point, dropping_point). Each record is validated
    against the returned quote. No automatic seat choice or bookings.
    """
    if not isinstance(selections, dict) or not callable(quote_call):
        raise ValueError('Selections and quote callable required')
    if type(max_quotes) is not int or not 1 <= max_quotes <= 3:
        raise ValueError('max_quotes must be 1..3')
    def lookup(*, origin, destination, journey_date):
        if type(journey_date) is not date:
            raise ValueError('Date required')
        key=(origin.strip().casefold(),destination.strip().casefold(),journey_date.isoformat())
        rows=tuple(selections.get(key, ()))
        if len(rows)>max_quotes:
            raise ValueError('Bus quote budget exceeded')
        validated=[]
        for row in rows:
            if not isinstance(row,(tuple,list)) or len(row)!=4 or any(
                not isinstance(x,str) or not x.strip() for x in row):
                raise ValueError('Invalid curated bus selection')
            bus_ref,seat,boarding,dropping=row
            response=quote_call(bus_ref,[seat],boarding,dropping)
            validated.append(normalize_seat_quote(
                response,expected_bus_ref=bus_ref,expected_seat=seat,
                expected_boarding=boarding,expected_dropping=dropping))
        return tuple(validated)
    return lookup


def make_curated_bus_search(selections, *, quote_call=quote_seats, max_quotes=2):
    return make_bus_search(make_curated_bus_lookup(
        selections,quote_call=quote_call,max_quotes=max_quotes))


def make_planned_rail_search(planner, *, travel_class='CC', quota='GN',
                             max_candidates=1, allow_rac=False):
    """Adapt an existing configured RequestPlanner to v2 rail previews.

    The planner owns RailOperationProvider, network timeouts and credit budgets.
    Input endpoints must already be explicit station codes, not city guesses.
    """
    if planner is None or not callable(getattr(planner,'execute',None)):
        raise ValueError('Configured RequestPlanner required')
    if type(max_candidates) is not int or not 1 <= max_candidates <= 3:
        raise ValueError('Rail candidate budget must be 1..3')
    def compare(*, origin, destination, journey_date):
        return compare_rail(planner,'routewise-v2-'+uuid4().hex,
                            origin=origin,destination=destination,
                            travel_date=journey_date,travel_class=travel_class,
                            quota=quota,max_candidates=max_candidates,
                            allow_rac=allow_rac)
    return make_rail_search(compare,allow_rac=allow_rac)
