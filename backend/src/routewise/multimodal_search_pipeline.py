"""Bounded multimodal search over known edges and injected read-only providers.

No implicit live calls, city-to-station inference, or booking. Estimates only
shortlist paths. Incomplete provider execution is reported, never hidden.
"""
from datetime import date, datetime
from .search_pipeline import PipelineResult
from .graph_discovery import discover_paths
from .provider_query_planner import plan_provider_queries
from .multimodal_provider_coordinator import execute_multimodal_plan
from .inventory_route_integration import build_routes_from_inventory
from .journey_preferences import TravelPreferences
from .provider_guard import ProviderGuard


def search_multimodal_known_network(edges, *, origin, destination, journey_date,
                                    guard, preferences=None, local_transfers=(),
                                    flight_search=None, bus_search=None,
                                    rail_search=None, allow_live_flights=False,
                                    max_paths=10, max_queries=20,
                                    max_executions=20, max_expansions=5000,
                                    max_results=10):
    if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
        raise ValueError('journey_date must be a date')
    if preferences is None:
        preferences = TravelPreferences()
    if not isinstance(preferences, TravelPreferences):
        raise ValueError('TravelPreferences required')
    if not isinstance(guard, ProviderGuard):
        raise ValueError('ProviderGuard required')
    graph = discover_paths(edges, origin, destination,
                           optimize=preferences.priority,
                           max_legs=preferences.max_transfers + 1,
                           max_expansions=max_expansions,
                           max_results=max_paths,
                           allowed_modes=tuple(m.value for m in preferences.allowed_modes))
    plan = plan_provider_queries(graph.paths, journey_date,
                                 max_queries=max_queries, max_paths=max_paths)
    execution = execute_multimodal_plan(
        plan, guard, flight_search=flight_search, bus_search=bus_search,
        rail_search=rail_search, allow_live_flights=allow_live_flights,
        max_executions=max_executions)
    report = build_routes_from_inventory(
        execution, origin_stop=origin, destination_stop=destination,
        preferences=preferences, local_transfers=local_transfers,
        max_results=max_results)
    warnings = []
    if graph.truncated:
        warnings.append('GRAPH_TRUNCATED')
    if plan.truncated:
        warnings.append('QUERY_PLAN_TRUNCATED')
    warnings.extend(report.incomplete_reasons)
    # Completeness only refers to this bounded plan, not all travel services.
    return PipelineResult(graph, plan, execution, report,
                          not warnings, tuple(dict.fromkeys(warnings)))

from dataclasses import dataclass


@dataclass(frozen=True)
class CityPipelineResult:
    graph: object
    plan: object
    execution: object
    city_candidates: tuple
    search_complete: bool
    warnings: tuple


def search_multimodal_city_network(edges, *, origin, destination, journey_date,
                                   registry, guard, preferences=None,
                                   flight_search=None, bus_search=None,
                                   rail_search=None, allow_live_flights=False,
                                   max_paths=10, max_queries=20,
                                   max_executions=20, max_expansions=5000,
                                   max_results=10,
                                   cross_stop_buffer_minutes=180):
    """City-level candidate search using existing graph, plan and execution layers.

    Registry is required; provider previews must carry recognized provider codes.
    Results are unverified intercity candidates, not door-to-door itineraries.
    """
    from dataclasses import replace
    from .location_registry import LocationRegistry
    from .location_pipeline_bridge import canonicalize_previews
    from .city_level_recommendations import build_preferred_city_candidates
    if not isinstance(registry, LocationRegistry):
        raise ValueError('LocationRegistry required')
    if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
        raise ValueError('journey_date must be a date')
    if not isinstance(guard, ProviderGuard):
        raise ValueError('ProviderGuard required')
    if preferences is None:
        preferences = TravelPreferences()
    if not isinstance(preferences, TravelPreferences):
        raise ValueError('TravelPreferences required')
    graph = discover_paths(
        edges, origin, destination, optimize=preferences.priority,
        max_legs=preferences.max_transfers + 1,
        max_expansions=max_expansions, max_results=max_paths,
        allowed_modes=tuple(m.value for m in preferences.allowed_modes))
    plan = plan_provider_queries(graph.paths, journey_date,
                                 max_queries=max_queries, max_paths=max_paths)
    # Resolve reviewed city/mode queries before any provider execution.
    # Expansion enforces the original plan budget and fails closed on ambiguity.
    from .location_pipeline_bridge import resolve_query_plan
    resolved = resolve_query_plan(plan, registry)
    execution = execute_multimodal_plan(
        resolved.plan, guard, flight_search=flight_search, bus_search=bus_search,
        rail_search=rail_search, allow_live_flights=allow_live_flights,
        max_executions=max_executions)
    # Fail closed on unknown/ambiguous provider terminal identities.
    normalized = canonicalize_previews(execution.inventory, registry)
    candidates = build_preferred_city_candidates(
        normalized, registry, origin, destination, preferences=preferences,
        max_results=max_results,
        cross_stop_buffer_minutes=cross_stop_buffer_minutes)
    warnings = []
    if graph.truncated:
        warnings.append('GRAPH_TRUNCATED')
    if plan.truncated:
        warnings.append('QUERY_PLAN_TRUNCATED')
    if execution.truncated:
        warnings.append('SEARCH_TRUNCATED')
    if execution.failed:
        warnings.append('PROVIDER_FAILURE')
    if execution.skipped:
        warnings.append('PROVIDER_SKIPPED')
    if not execution.outcomes:
        warnings.append('NO_PROVIDER_QUERIES')
    if any(o.status != 'OK' for o in execution.outcomes) and not (execution.failed or execution.skipped):
        warnings.append('INCOMPLETE_PROVIDER_OUTCOMES')
    if any(c['local_transfer_may_be_required'] for c in candidates):
        warnings.append('LOCAL_TRANSFER_UNVERIFIED')
    warnings.append('CITY_CANDIDATES_NOT_VERIFIED_ITINERARIES')
    # Completeness covers bounded provider research only; not global optimality.
    research_complete = not any(w in warnings for w in (
        'GRAPH_TRUNCATED', 'QUERY_PLAN_TRUNCATED', 'SEARCH_TRUNCATED',
        'PROVIDER_FAILURE', 'PROVIDER_SKIPPED', 'NO_PROVIDER_QUERIES',
        'INCOMPLETE_PROVIDER_OUTCOMES'))
    return CityPipelineResult(graph, plan, execution, tuple(candidates),
                              research_complete, tuple(dict.fromkeys(warnings)))
