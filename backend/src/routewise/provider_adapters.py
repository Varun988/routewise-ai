"""Validated provider adapters for the existing guarded multimodal coordinator.

No direct network calls. Caller supplies read-only railway comparison or validated
seat-quote lookup. Guarding, caching and session budgets remain the coordinator's job.
An incomplete rail comparison fails closed because the v0.10.9 coordinator cannot
represent per-adapter partial results. No nationwide completeness is claimed.
"""
from datetime import date, datetime
from contextvars import ContextVar
from contextlib import contextmanager

# ROUTEWISE_V2_REQUEST_SCOPED_RAC_2027
_request_allow_rac = ContextVar('routewise_rail_allow_rac', default=None)

@contextmanager
def rail_rac_request_scope(allow_rac):
    if type(allow_rac) is not bool:
        raise ValueError('Boolean RAC preference required')
    token = _request_allow_rac.set(allow_rac)
    try:
        yield
    finally:
        _request_allow_rac.reset(token)

def effective_rail_rac(default):
    requested = _request_allow_rac.get()
    return default if requested is None else requested
from .providers.rail_compare import RailComparison
from .providers.abhibus_quote import BusSeatQuote
from .providers.preview_bridges import (
    rail_comparison_to_previews, bus_seat_quote_to_preview,
)


class IncompleteRailInventory(RuntimeError):
    pass

class RailLookupIncomplete(IncompleteRailInventory):
    pass

class RailScheduleInvalid(IncompleteRailInventory):
    pass

class RailFareInvalid(IncompleteRailInventory):
    pass

class RailAvailabilityInvalid(IncompleteRailInventory):
    pass

class RailLegInvalid(IncompleteRailInventory):
    pass

class RailPreviewRejected(IncompleteRailInventory):
    pass

class RailCandidateRejected(IncompleteRailInventory):
    pass


def _classify_rail_incompleteness(comparison, batch):
    """Classify a rejected batch from safe fixed reasons, not raw provider data.

    Every class remains an IncompleteRailInventory. No partial results released.
    """
    reasons=[reason for _,reason in batch.rejected if isinstance(reason,str)]
    if comparison.incomplete or 'provider incomplete' in reasons:
        return RailLookupIncomplete
    for marker,cls in (
        ('validation failed:SCHEDULE',RailScheduleInvalid),
        ('validation failed:FARE',RailFareInvalid),
        ('validation failed:AVAILABILITY',RailAvailabilityInvalid),
        ('validation failed:LEG_COMPOSITION',RailLegInvalid),
        ('preview validation failed',RailPreviewRejected),
    ):
        if marker in reasons:return cls
    return RailCandidateRejected


class RailFareFreshnessUnverified(RuntimeError):
    """Rail provider returned only rejected cached-fare candidates."""
    pass


class InvalidProviderInventory(ValueError):
    pass


def _query(origin, destination, journey_date):
    if (not isinstance(origin, str) or not origin.strip() or
        not isinstance(destination, str) or not destination.strip() or
        origin.strip().casefold() == destination.strip().casefold() or
        not isinstance(journey_date, date) or isinstance(journey_date, datetime)):
        raise InvalidProviderInventory('Invalid provider query')


def make_rail_search(compare, *, allow_rac=False, allow_indicative_fares=False):
    """Wrap injected compare(origin=...,destination=...,journey_date=...).

    The compare callable must already use the existing request planner, rail
    provider controls, and station-code mapping. This adapter does not infer
    codes from city names or enable live access.
    """
    if not callable(compare) or type(allow_rac) is not bool or type(allow_indicative_fares) is not bool:
        raise ValueError('Callable compare and boolean policies required')

    def search(*, origin, destination, journey_date):
        _query(origin, destination, journey_date)
        comparison = compare(origin=origin, destination=destination,
                             journey_date=journey_date)
        if not isinstance(comparison, RailComparison):
            raise InvalidProviderInventory('RailComparison required')
        batch = rail_comparison_to_previews(comparison, allow_indicative_fares=allow_indicative_fares)
        if batch.incomplete:
            # Only this fully executed, single-cause case is distinguished.
            # Never release partial inventory or silently accept cached fares.
            if (not comparison.incomplete and not comparison.journeys
                    and comparison.rejected
                    and all(reason == 'fare freshness unverified'
                            for _, reason in comparison.rejected)):
                raise RailFareFreshnessUnverified('Rail fare freshness unverified')
            raise _classify_rail_incompleteness(comparison,batch)('Rail comparison incomplete; results withheld')
        previews = tuple(batch.previews)
        if not effective_rail_rac(allow_rac):
            previews = tuple(p for p in previews if p.availability_status != 'RAC')
        return previews
    return search


def make_bus_search(lookup):
    """Wrap a validated seat-specific quote lookup; NOT general bus search.

    lookup must return an iterable of BusSeatQuote for the exact city pair/date.
    It must be explicitly injected; unstructured AbhiBus MCP text is rejected.
    """
    if not callable(lookup):
        raise ValueError('Callable bus lookup required')

    def search(*, origin, destination, journey_date):
        _query(origin, destination, journey_date)
        records = lookup(origin=origin, destination=destination,
                         journey_date=journey_date)
        if records is None:
            raise InvalidProviderInventory('Missing bus lookup result')
        quotes = tuple(records)
        if any(not isinstance(q, BusSeatQuote) for q in quotes):
            raise InvalidProviderInventory('Validated BusSeatQuote required')
        if any(q.travel_date != journey_date for q in quotes):
            raise InvalidProviderInventory('Bus quote date mismatch')
        return tuple(bus_seat_quote_to_preview(q, origin_city=origin,
                                              destination_city=destination)
                     for q in quotes)
    return search
