"""End-to-end bounded search on known graph edges and available provider data.

Only the Kiwi flight execution bridge is connected. Other modes remain
unavailable until normalized provider adapters are explicitly integrated.
Never claim global optimality or confirmed booking.
"""
from dataclasses import dataclass
from datetime import date, datetime
from .graph_discovery import discover_paths
from .provider_query_planner import plan_provider_queries
from .provider_coordinator import execute_query_plan
from .inventory_route_integration import build_routes_from_inventory
from .journey_preferences import TravelPreferences
from .provider_guard import ProviderGuard


@dataclass(frozen=True)
class PipelineResult:
    graph: object
    plan: object
    execution: object
    route_report: object
    complete_for_planned_search: bool
    warnings: tuple[str, ...]


def search_known_network(edges, *, origin, destination, journey_date,
                         guard: ProviderGuard, preferences=None,
                         local_transfers=(), flight_search=None,
                         allow_live=False, max_paths=10,
                         max_queries=20, max_executions=20,
                         max_expansions=5000, max_results=10):
    """Perform an opt-in, bounded search. Inject flight_search for offline tests.

    Estimates drive graph shortlisting only. Live fares and schedules govern
    the final rank. Results cover only queried inventory, not all India.
    """
    if not isinstance(journey_date,date) or isinstance(journey_date,datetime):
        raise ValueError('journey_date must be a date')
    if preferences is None:
        preferences=TravelPreferences()
    if not isinstance(preferences,TravelPreferences):
        raise ValueError('TravelPreferences required')
    if not isinstance(guard,ProviderGuard):
        raise ValueError('ProviderGuard required')
    graph=discover_paths(edges,origin,destination,optimize=preferences.priority,
                         max_legs=preferences.max_transfers+1,
                         max_expansions=max_expansions,max_results=max_paths,
                         allowed_modes=tuple(mode.value for mode in preferences.allowed_modes))
    plan=plan_provider_queries(graph.paths,journey_date,max_queries=max_queries,
                               max_paths=max_paths)
    execution=execute_query_plan(plan,guard,flight_search=flight_search,
                                 allow_live=allow_live,max_executions=max_executions)
    report=build_routes_from_inventory(execution,origin_stop=origin,
                                      destination_stop=destination,
                                      preferences=preferences,
                                      local_transfers=local_transfers,
                                      max_results=max_results)
    warnings=[]
    if graph.truncated:
        warnings.append('GRAPH_TRUNCATED')
    if plan.truncated:
        warnings.append('QUERY_PLAN_TRUNCATED')
    warnings.extend(report.incomplete_reasons)
    # A complete planned search is not a guarantee of nationwide coverage.
    return PipelineResult(graph,plan,execution,report,
                          not warnings,tuple(dict.fromkeys(warnings)))
