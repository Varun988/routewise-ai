"""Dynamic multicity discovery from reviewed evidence, never invented services.

This is a topology stage. Live ticket inventory still comes from guarded v2 adapters.
"""
from dataclasses import dataclass
from pathlib import Path
from .curated_network_manifest import load_curated_network
from .provider_topology_discovery import collect_topology_edges
from .graph_discovery import discover_paths

@dataclass(frozen=True)
class NetworkCoverage:
    origin: str
    destination: str
    city_paths: tuple[tuple[str, ...], ...]
    network_cities: int
    network_edges: int
    source_attempted: bool
    source_failed: bool
    truncated: bool
    warnings: tuple[str, ...]
    complete: bool = False
    note: str = 'Topology hints only; no live service or global optimality guaranteed.'


def discover_reviewed_multicity(manifest_path, origin, destination, *, source=None,
                                enable_source=False, max_source_edges=100,
                                max_legs=4, max_paths=20, max_expansions=5000):
    """Explore arbitrary *supported* city pairs, with bounded opt-in edge hints.

    Injected source must be authorized, rate-limited and reviewed by caller.
    A source failure retains known reviewed edges; no fabricated fallbacks.
    """
    if type(max_legs) is not int or not 1 <= max_legs <= 4:
        raise ValueError('max_legs must be 1..4')
    if type(max_paths) is not int or not 1 <= max_paths <= 20:
        raise ValueError('max_paths must be 1..20')
    if type(max_expansions) is not int or not 1 <= max_expansions <= 5000:
        raise ValueError('max_expansions must be 1..5000')
    edges, registry = load_curated_network(manifest_path)
    start, end = registry.city(origin), registry.city(destination)
    if start.casefold() == end.casefold():
        raise ValueError('Origin and destination must differ')
    report = collect_topology_edges(
        edges, origin=start, destination=end, source=source,
        enable_source=enable_source, max_source_edges=max_source_edges)
    # Injected hints are only accepted if their endpoint cities/modes exist
    # in the reviewed stop registry; unknown hints must not create phantom stops.
    modes = {(s.city.casefold(), s.mode.upper()) for s in registry.stops}
    eligible = tuple(e for e in report.edges if
        (e.origin.casefold(), e.mode.upper()) in modes and
        (e.destination.casefold(), e.mode.upper()) in modes)
    dropped = len(report.edges) - len(eligible)
    result = discover_paths(eligible, start, end, max_legs=max_legs,
                            max_results=max_paths, max_expansions=max_expansions)
    warnings = list(report.warnings)
    if dropped:
        warnings.append('UNREGISTERED_TOPOLOGY_HINTS_REJECTED')
    if not result.paths:
        warnings.append('NO_DISCOVERED_PATH_IN_REVIEWED_COVERAGE')
    if result.truncated:
        warnings.append('PATH_DISCOVERY_TRUNCATED')
    return NetworkCoverage(start, end,
        tuple(tuple(p.cities) for p in result.paths),
        len({s.city.casefold() for s in registry.stops}), len(eligible),
        report.source_attempted, report.source_failed,
        bool(report.truncated or result.truncated), tuple(dict.fromkeys(warnings)))


def search_reviewed_multicity(manifest_path, *, origin, destination, journey_date,
                               guard, flight_search=None, bus_search=None,
                               rail_search=None, allow_live_flights=False,
                               max_queries=6, max_executions=6,
                               max_results=10, preferences=None):
    """Delegate reviewed graph to the existing guarded inventory search.

    Does not enable the guard or any provider itself. Caller must explicitly
    supply configured adapters and guard. No nationwide completeness claim.
    """
    from .curated_network_manifest import load_curated_network
    from .provider_topology_discovery import search_with_topology_source
    edges, registry = load_curated_network(manifest_path)
    return search_with_topology_source(
        edges, origin=origin, destination=destination,
        journey_date=journey_date, registry=registry, guard=guard,
        source=None, enable_source=False, flight_search=flight_search,
        bus_search=bus_search, rail_search=rail_search,
        allow_live_flights=allow_live_flights, max_queries=max_queries,
        max_executions=max_executions, max_results=max_results,
        preferences=preferences)
