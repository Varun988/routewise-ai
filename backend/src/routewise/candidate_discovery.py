"""Bounded offline candidate-city discovery for RouteWise AI.

Only supplied NetworkEdge records are considered. No new connections, fares,
provider calls or transfer guarantees are inferred.
"""
from dataclasses import dataclass
from .graph_discovery import NetworkEdge, GraphDiscoveryError, _city, discover_paths


@dataclass(frozen=True)
class CandidateDiscovery:
    cities: tuple[str, ...]
    edges: tuple[NetworkEdge, ...]
    paths: tuple
    expansions: int
    truncated: bool
    total_input_edges: int


def discover_candidate_network(edges, origin, destination, *, optimize='CHEAPEST',
                               max_legs=3, max_expansions=5000, max_paths=10,
                               max_candidates=30,
                               allowed_modes=('TRAIN', 'BUS', 'FLIGHT')):
    """Shortlist complete paths; never include disconnected speculative hops.

    Budget exhaustion is visible via `truncated`. All paths use only provided
    directed edges. This is a shortlist, not proof of globally cheapest travel.
    """
    if type(max_candidates) is not int or not 0 <= max_candidates <= 10000:
        raise GraphDiscoveryError('Invalid max_candidates')
    start, goal = _city(origin), _city(destination)
    supplied = tuple(edges)
    if any(not isinstance(e, NetworkEdge) for e in supplied):
        raise GraphDiscoveryError('NetworkEdge required')
    result = discover_paths(supplied, start, goal, optimize=optimize,
                            max_legs=max_legs, max_expansions=max_expansions,
                            max_results=max_paths, allowed_modes=allowed_modes)
    chosen, cities, selected_edges = [], [], []
    seen_cities, seen_edges = set(), set()
    skipped = False
    for path in result.paths:
        mids = tuple(_city(c) for c in path.cities[1:-1])
        new = tuple(c for c in mids if c not in seen_cities)
        if len(seen_cities) + len(set(new)) > max_candidates:
            skipped = True
            continue
        chosen.append(path)
        for city in new:
            if city not in seen_cities:
                seen_cities.add(city)
                cities.append(city)
        for edge in path.edges:
            key = (_city(edge.origin), _city(edge.destination), edge.mode.upper(),
                   edge.estimated_fare_paise, edge.estimated_duration_minutes)
            if key not in seen_edges:
                seen_edges.add(key)
                selected_edges.append(edge)
    return CandidateDiscovery(tuple(cities), tuple(selected_edges), tuple(chosen),
                              result.expansions, result.truncated or skipped,
                              len(supplied))


def search_discovered_located_network(edges, *, origin, destination, journey_date,
                                      registry, guard, preferences=None,
                                      max_candidates=30, max_paths=10,
                                      max_expansions=5000, **kwargs):
    """Opt-in adapter to existing located search, with no implicit live calls.

    Pass the same provider guard and explicit registry as search_located_network.
    Candidate budget is applied before provider planning; the located pipeline
    still enforces query/execution budgets and transfer feasibility.
    """
    from .located_multimodal_pipeline import search_located_network, _city_and_endpoints
    from .journey_preferences import TravelPreferences
    if preferences is None:
        preferences = TravelPreferences()
    if not isinstance(preferences, TravelPreferences):
        raise ValueError('TravelPreferences required')
    source_city, _ = _city_and_endpoints(registry, origin)
    target_city, _ = _city_and_endpoints(registry, destination)
    discovery = discover_candidate_network(
        edges, source_city, target_city, optimize=preferences.priority,
        max_legs=preferences.max_transfers + 1, max_expansions=max_expansions,
        max_paths=max_paths, max_candidates=max_candidates,
        allowed_modes=tuple(m.value for m in preferences.allowed_modes))
    result = search_located_network(
        discovery.edges, origin=origin, destination=destination,
        journey_date=journey_date, registry=registry, guard=guard,
        preferences=preferences, max_paths=max_paths,
        max_expansions=max_expansions, **kwargs)
    from dataclasses import replace
    if discovery.truncated:
        warnings = tuple(dict.fromkeys((*result.warnings, 'CANDIDATE_DISCOVERY_TRUNCATED')))
        result = replace(result, warnings=warnings, complete=False)
    return discovery, result
