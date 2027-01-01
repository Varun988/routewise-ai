from routewise.core.config import get_settings
"""Guarded read-only Kiwi search bridge. No bookings, no automatic live calls.

This does not modify the existing Kiwi adapter. The caller owns a ProviderGuard
instance and must explicitly enable live mode for actual provider traffic.
"""
import os
from ..provider_guard import ProviderGuard, GuardError
from ..provider_query_planner import ProviderQuery
from .kiwi_mcp import INDIAN_AIRPORTS, search_direct_flights


class AirportResolutionError(ValueError):
    pass


# Deliberately small and explicit. No guesswork for station/airport identities.
CITY_AIRPORTS = {
    'bengaluru': 'BLR', 'bangalore': 'BLR', 'delhi': 'DEL',
    'new delhi': 'DEL', 'mumbai': 'BOM', 'bombay': 'BOM',
    'hyderabad': 'HYD', 'chennai': 'MAA', 'kolkata': 'CCU',
    'ahmedabad': 'AMD', 'pune': 'PNQ', 'jaipur': 'JAI',
    'kochi': 'COK', 'lucknow': 'LKO', 'goa': None,
}


def resolve_airport(value):
    if not isinstance(value, str) or not value.strip():
        raise AirportResolutionError('Airport or city required')
    name = value.strip().casefold()
    code = name.upper() if name.upper() in INDIAN_AIRPORTS else CITY_AIRPORTS.get(name)
    if code is None or code not in INDIAN_AIRPORTS:
        raise AirportResolutionError('Ambiguous or unsupported Indian airport')
    return code


def guarded_flight_search(query: ProviderQuery, guard: ProviderGuard, *,
                          flight_search=None, allow_live=False):
    """Return GuardResult containing normalized OptionPreview flight offers.

    flight_search is a test/integration injection point. If absent, BOTH
    allow_live=True and ROUTEWISE_LIVE_FLIGHT_ENABLED=1 are required.
    """
    if not isinstance(query, ProviderQuery) or query.mode.upper() != 'FLIGHT':
        raise ValueError('FLIGHT ProviderQuery required')
    if not isinstance(guard, ProviderGuard):
        raise ValueError('ProviderGuard required')
    origin, destination = resolve_airport(query.origin), resolve_airport(query.destination)
    if origin == destination:
        raise AirportResolutionError('Identical airports')
    if flight_search is None:
        if allow_live is not True or not get_settings().routewise_live_flight_enabled:
            raise GuardError('Live Kiwi search disabled')
        flight_search = search_direct_flights
    elif not callable(flight_search):
        raise ValueError('flight_search must be callable')
    # Canonical IATA keys deduplicate Delhi/DEL aliases in the cache.
    canonical = ProviderQuery('FLIGHT', origin, destination,
                              query.journey_date, query.tentative_date)
    def execute(q):
        return tuple(flight_search(origin=q.origin, destination=q.destination,
                                   journey_date=q.journey_date))
    return guard.run('kiwi', canonical, execute)
