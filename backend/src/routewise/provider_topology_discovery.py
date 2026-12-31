"""Opt-in external topology bridge; never calls live APIs on its own.

Injected discovery sources return NetworkEdge hints, not bookable services.
Existing candidate discovery, located pipeline and provider guards are reused.
"""
from dataclasses import dataclass
from .graph_discovery import NetworkEdge, _city
from .candidate_discovery import search_discovered_located_network


class TopologySourceError(ValueError):
    pass


@dataclass(frozen=True)
class TopologyDiscoveryReport:
    edges: tuple[NetworkEdge, ...]
    source_attempted: bool
    source_failed: bool
    truncated: bool
    warnings: tuple[str, ...]


def collect_topology_edges(known_edges, *, origin, destination,
                           source=None, max_source_edges=100, enable_source=False):
    """Read at most one injected topology response; fail closed on source errors.

    The source is called as source(origin, destination, max_source_edges).
    It must enforce its own network authorization, timeout and rate limiting.
    This bridge does not use the inventory ProviderGuard, which accepts only
    ticket queries and must not be repurposed for network discovery.
    """
    if type(max_source_edges) is not int or not 0 <= max_source_edges <= 10000:
        raise TopologySourceError('Invalid max_source_edges')
    start, goal = _city(origin), _city(destination)
    known = tuple(known_edges)
    if any(not isinstance(e, NetworkEdge) for e in known):
        raise TopologySourceError('NetworkEdge required')
    if source is not None and not callable(source):
        raise TopologySourceError('source must be callable')
    if not isinstance(enable_source, bool):
        raise TopologySourceError('enable_source must be bool')
    seen, merged = set(), []
    def add(edge):
        key = (_city(edge.origin), _city(edge.destination), edge.mode.strip().upper(),
               edge.estimated_fare_paise, edge.estimated_duration_minutes)
        if key not in seen:
            seen.add(key)
            merged.append(edge)
    for edge in known:
        add(edge)
    attempted = bool(enable_source and source is not None and max_source_edges)
    failed, truncated, warnings = False, False, []
    if attempted:
        try:
            response = source(start, goal, max_source_edges)
            if isinstance(response, (str, bytes)):
                raise TopologySourceError('Invalid topology response')
            # Limit consumption even when source is a generator.
            iterator = iter(response)
            fresh = []
            for _ in range(max_source_edges + 1):
                try:
                    edge = next(iterator)
                except StopIteration:
                    break
                if not isinstance(edge, NetworkEdge):
                    raise TopologySourceError('Source returned non-NetworkEdge')
                fresh.append(edge)
            if len(fresh) > max_source_edges:
                truncated = True
                warnings.append('TOPOLOGY_SOURCE_TRUNCATED')
            for edge in fresh[:max_source_edges]:
                add(edge)
        except Exception:
            failed = True
            warnings.append('TOPOLOGY_SOURCE_FAILED')
            # Discard partial source data on any failure.
            merged, seen = [], set()
            for edge in known:
                add(edge)
    elif enable_source and source is None:
        warnings.append('TOPOLOGY_SOURCE_NOT_CONFIGURED')
    return TopologyDiscoveryReport(tuple(merged), attempted, failed,
                                   truncated, tuple(warnings))


def search_with_topology_source(known_edges, *, origin, destination,
                                journey_date, registry, guard, source=None,
                                enable_source=False, max_source_edges=100,
                                **kwargs):
    """Reuse v0.11.9 and v0.11.7 pipeline after opt-in edge augmentation."""
    from .located_multimodal_pipeline import _city_and_endpoints
    from dataclasses import replace
    start, _ = _city_and_endpoints(registry, origin)
    goal, _ = _city_and_endpoints(registry, destination)
    topology = collect_topology_edges(known_edges, origin=start,
                                      destination=goal, source=source,
                                      enable_source=enable_source,
                                      max_source_edges=max_source_edges)
    candidates, result = search_discovered_located_network(
        topology.edges, origin=origin, destination=destination,
        journey_date=journey_date, registry=registry, guard=guard, **kwargs)
    if topology.warnings:
        warnings = tuple(dict.fromkeys((*result.warnings, *topology.warnings)))
        result = replace(result, warnings=warnings, complete=False)
    return topology, candidates, result
