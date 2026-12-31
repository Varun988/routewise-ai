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
