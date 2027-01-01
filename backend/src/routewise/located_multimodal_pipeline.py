"""Location-aware opt-in multimodal orchestration, never implicit live access.

Graph edges are CITY-level hints. Provider queries are resolved using a curated
registry. Provider-shaped previews are canonicalized to exact stop identities.
City endpoints allow any *listed* stop, but exclude ground access/egress costs.
No unconfigured cross-stop connection is assumed.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime
from .location_registry import LocationRegistry, LocationResolutionError
from .location_pipeline_bridge import resolve_query_plan, canonicalize_previews
from .graph_discovery import discover_paths
from .provider_query_planner import plan_provider_queries
from .multimodal_provider_coordinator import execute_multimodal_plan
from .inventory_route_integration import build_routes_from_inventory
from .journey_preferences import TravelPreferences
from .provider_guard import ProviderGuard
from .city_comparison_v0150 import diversify_paths, compare_intercity_fares
from .city_connection_candidates import find_city_candidates
from .conditional_route_candidates import conditional_two_leg_candidates


@dataclass(frozen=True)
class LocatedSearchResult:
    graph: object
    plan: object
    execution: object
    routes: tuple
    warnings: tuple
    complete: bool
    access_egress_included: bool = False
    booking_guaranteed: bool = False
    city_connection_candidates: tuple = ()
    intercity_comparisons: tuple = ()
    conditional_routes: tuple = ()


def _city_and_endpoints(registry, name):
    try:
        stop = registry.stop(name)
    except LocationResolutionError:
        city = registry.city(name)
        stops = tuple(s.stop_id for s in registry.stops if s.city.casefold() == city)
    else:
        city, stops = stop.city.casefold(), (stop.stop_id,)
    if not stops or len(stops) > 8:
        raise LocationResolutionError('City endpoint has no stops or exceeds 8-stop limit')
    return city, stops


def search_located_network(edges, *, registry, origin, destination, journey_date,
                           guard, preferences=None, flight_search=None,
                           bus_search=None, rail_search=None,
                           allow_live_flights=False, max_paths=10,
                           max_queries=20, max_executions=20,
                           max_results=10, max_expansions=5000,
                           curated_bus_coverage=None):
    """End-to-end bounded search. Unknown locations fail before provider execution.

    Injected adapters must return validated OptionPreview records using provider
    codes. Explicit transfers come exclusively from registry.transfers.
    """
    if not isinstance(registry, LocationRegistry):
        raise LocationResolutionError('LocationRegistry required')
    if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
        raise ValueError('journey_date must be a date')
    if not isinstance(guard, ProviderGuard):
        raise ValueError('ProviderGuard required')
    if preferences is None:
        preferences = TravelPreferences()
    if not isinstance(preferences, TravelPreferences):
        raise ValueError('TravelPreferences required')
    if type(max_results) is not int or not 1 <= max_results <= 10:
        raise ValueError('max_results must be 1..10')
    source_city, starts = _city_and_endpoints(registry, origin)
    target_city, ends = _city_and_endpoints(registry, destination)
    graph = discover_paths(edges, source_city, target_city,
                           optimize=preferences.priority,
                           max_legs=preferences.max_transfers+1,
                           max_expansions=max_expansions,
                           max_results=max_paths,
                           allowed_modes=tuple(m.value for m in preferences.allowed_modes))
    from .core.config import get_settings
    # Adapter presence is not a booking or route/date coverage guarantee.
    available_modes = frozenset(
        mode for mode, adapter in (
            ('TRAIN', rail_search), ('BUS', bus_search),
            ('FLIGHT', flight_search if flight_search is not None else (True if allow_live_flights else None)))
        if adapter is not None)
    unavailable_path_present = any(
        any(edge.mode.strip().upper() not in available_modes for edge in path.edges)
        for path in graph.paths)
    # Curated coverage is a provider-call safety boundary, not a terminal
    # fanout preference. Always use whole-path preflight for curated searches.
    if get_settings().routewise_multi_terminal_enabled or curated_bus_coverage is not None:
        from .multi_terminal_resolution import select_bounded_terminal_paths
        raw_plan, resolved = select_bounded_terminal_paths(
            diversify_paths(graph.paths), journey_date, registry,
            max_queries=max_queries, max_paths=max_paths,
            available_modes=available_modes,
            curated_bus_coverage=curated_bus_coverage)
    else:
        raw_plan = plan_provider_queries(diversify_paths(graph.paths), journey_date,
                                         max_queries=max_queries, max_paths=max_paths)
        resolved = resolve_query_plan(raw_plan, registry)
    # All endpoint ambiguity is resolved before any provider execution.
    execution = execute_multimodal_plan(
        resolved.plan, guard, flight_search=flight_search,
        bus_search=bus_search, rail_search=rail_search,
        allow_live_flights=allow_live_flights, max_executions=max_executions)
    normalized = canonicalize_previews(execution.inventory, registry)
    indicative_rail_present = any(p.data_mode == 'RAIL_INDICATIVE_FARE'
                                  for p in normalized)
    exact_execution = replace(execution, inventory=normalized)
    routes, warnings = [], []

    # Reflect provider execution outcomes in search completeness.
    # Never expose raw provider exceptions or response content.
    statuses = {outcome.status for outcome in execution.outcomes}

    if 'FAILED' in statuses:
        warnings.append('PROVIDER_QUERY_FAILED')
    if indicative_rail_present:
        warnings.append('RAIL_INDICATIVE_FARE_PRESENT')
    if 'FARE_FRESHNESS_UNVERIFIED' in statuses:
        warnings.append('RAIL_FARE_FRESHNESS_UNVERIFIED')

    if 'PROVIDER_UNAVAILABLE' in statuses or unavailable_path_present:
        warnings.append('PROVIDER_UNAVAILABLE')
    if curated_bus_coverage is not None and any(
            any(edge.mode.strip().upper() == 'BUS' for edge in path.edges)
            for path in graph.paths):
        from .multi_terminal_resolution import path_has_curated_bus_coverage
        if any(not path_has_curated_bus_coverage(
                path, journey_date, curated_bus_coverage)
                for path in graph.paths
                if all(edge.mode.strip().upper() in available_modes
                       for edge in path.edges)):
            warnings.append('CURATED_BUS_COVERAGE_UNAVAILABLE')

    if 'BUDGET_SKIPPED' in statuses:
        warnings.append('PROVIDER_QUERY_BUDGET_SKIPPED')

    if execution.truncated:
        warnings.append('PROVIDER_EXECUTION_TRUNCATED')

    if graph.truncated:
        warnings.append('GRAPH_TRUNCATED')
    if raw_plan.truncated:
        warnings.append('QUERY_PLAN_TRUNCATED')
    for start in starts:
        for end in ends:
            if start.casefold() == end.casefold():
                continue
            report = build_routes_from_inventory(
                exact_execution, origin_stop=start, destination_stop=end,
                preferences=preferences, local_transfers=registry.transfers,
                max_results=max_results)
            warnings.extend(report.incomplete_reasons)
            routes.extend(report.routes)
    # Dedupe overlapping endpoint scans without conflating distinct services.
    unique = {}
    for route in routes:
        key = (tuple((leg.mode.value,leg.provider,leg.service_id,
                      leg.origin_stop,leg.destination_stop,leg.departure,
                      leg.arrival,leg.fare_paise) for leg in route.legs),
               tuple((t.origin_stop,t.destination_stop,t.duration_minutes,t.fare_paise)
                     if t is not None else None for t in route.transfers))
        unique[key] = route
    ordered = list(unique.values())
    if preferences.priority == 'CHEAPEST':
        ordered.sort(key=lambda r:(r.total_fare_paise,r.duration_minutes,len(r.legs)))
    else:
        ordered.sort(key=lambda r:(r.duration_minutes,r.total_fare_paise,len(r.legs)))
    if not ordered:
        warnings.append('NO_FEASIBLE_ROUTES')
    # The route cost includes only service and explicitly configured transfers.
    # City access/egress is NOT represented, so do not claim door-to-door cheapest.
    warnings.append('CITY_ACCESS_EGRESS_NOT_PRICED')
    city_candidates = find_city_candidates(normalized, registry, origin, destination, preferences, limit=max_results)
    if city_candidates:
        warnings.append('UNVERIFIED_CITY_CONNECTION_CANDIDATES')
    warnings = tuple(dict.fromkeys(warnings))
    conditional_routes = conditional_two_leg_candidates(
        normalized, registry, starts, ends, preferences, limit=max_results)
    comparisons = compare_intercity_fares(ordered[:max_results], city_candidates, preferences.priority, limit=max_results)
    return LocatedSearchResult(graph, resolved.plan, exact_execution,
                               tuple(ordered[:max_results]), warnings,
                               not any(w != 'CITY_ACCESS_EGRESS_NOT_PRICED' for w in warnings),
                               city_connection_candidates=city_candidates,
                               intercity_comparisons=comparisons,
                               conditional_routes=conditional_routes)
