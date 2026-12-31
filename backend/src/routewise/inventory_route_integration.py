"""Connect normalized provider inventory to existing deterministic routing.

This does not discover, fetch or invent any service. Incomplete provider search
is explicitly reported; results are never booking-confirmed or globally optimal.
"""
from dataclasses import dataclass
from .provider_coordinator import ExecutionReport
from .option_previews import OptionPreview
from .journey_preferences import TravelPreferences, search_previews


class InventoryIntegrationError(ValueError):
    pass


@dataclass(frozen=True)
class RouteSearchReport:
    routes: tuple
    inventory_count: int
    provider_outcomes: tuple
    search_complete: bool
    incomplete_reasons: tuple[str, ...]
    verified_itinerary: bool = False
    booking_guaranteed: bool = False


def build_routes_from_inventory(report: ExecutionReport, *, origin_stop: str,
                                destination_stop: str, preferences=None,
                                local_transfers=(), max_results=10, policy=None):
    """Build feasible route previews from already collected OptionPreview inventory.

    Stop identities are exact. Airport-to-station transfer estimates must be
    supplied explicitly, never inferred. Unrecognized inventory is rejected.
    """
    if not isinstance(report, ExecutionReport):
        raise InventoryIntegrationError('ExecutionReport required')
    if preferences is None:
        preferences = TravelPreferences()
    if not isinstance(preferences, TravelPreferences):
        raise InventoryIntegrationError('TravelPreferences required')
    if type(max_results) is not int or not 1 <= max_results <= 50:
        raise InventoryIntegrationError('max_results must be 1..50')
    if any(not isinstance(item, OptionPreview) for item in report.inventory):
        raise InventoryIntegrationError('Non-normalized provider inventory')
    reasons = []
    if report.truncated:
        reasons.append('SEARCH_TRUNCATED')
    if report.failed:
        reasons.append('PROVIDER_FAILURE')
    if report.skipped:
        reasons.append('PROVIDER_SKIPPED')
    if not report.outcomes:
        reasons.append('NO_PROVIDER_QUERIES')
    if any(o.status != 'OK' for o in report.outcomes) and not (report.failed or report.skipped):
        reasons.append('INCOMPLETE_PROVIDER_OUTCOMES')
    routes = search_previews(
        report.inventory, origin_stop=origin_stop, destination_stop=destination_stop,
        preferences=preferences, local_transfers=local_transfers,
        max_results=max_results, policy=policy)
    return RouteSearchReport(tuple(routes), len(report.inventory), report.outcomes,
                             not reasons, tuple(reasons))
