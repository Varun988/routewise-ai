"""Opt-in research evidence for existing reviewed V2 topology.

Only approved V2 edges can be selected. Research never creates fare estimates,
city identities, flight services, transfer edges, or live inventory.
"""
from dataclasses import dataclass
from datetime import date
from .api.v2 import V2Config
from .research_graph_adapter import ResearchGraph
from .provider_topology_discovery import search_with_topology_source


@dataclass(frozen=True)
class ResearchEvidence:
    mode: str
    origin_stop: str
    destination_stop: str
    service_ids: tuple[str, ...]
    status: str = 'STATIC_UNVERIFIED'


@dataclass(frozen=True)
class ResearchBackedResult:
    evidence: tuple[ResearchEvidence, ...]
    rejected_reviewed_edges: int
    topology: object
    candidates: object
    result: object
    research_complete: bool = False


def search_research_backed(config, graph_path, *, origin, destination,
                           journey_date, preferences=None, max_reviewed_edges=20,
                           max_hops=200, max_results=5):
    """Run guarded V2 search using ONLY reviewed edges with graph evidence.

    The registry must have exact provider_code matching namespaced rail/bus IDs.
    Flight reviewed edges are retained for authorized live flight discovery.
    Missing graph evidence never manufactures a transport service.
    """
    if not isinstance(config, V2Config):
        raise ValueError('V2Config required')
    if not isinstance(journey_date, date):
        raise ValueError('journey_date required')
    if type(max_reviewed_edges) is not int or not 1 <= max_reviewed_edges <= 20:
        raise ValueError('Invalid max_reviewed_edges')
    if type(max_results) is not int or not 1 <= max_results <= 10:
        raise ValueError('Invalid max_results')
    graph = ResearchGraph(graph_path)
    approved = config.edges[:max_reviewed_edges]
    # Build a registry-backed exact city/mode -> stop identity lookup.
    identities = {}
    for stop in config.registry.stops:
        mode = stop.mode.upper()
        if mode not in ('TRAIN','BUS'):
            continue
        code = stop.provider_code
        if not isinstance(code, str):
            continue
        identity = ('rail:' + code) if mode == 'TRAIN' else code
        if mode == 'BUS' and not identity.startswith('bus:'):
            continue
        identities.setdefault((stop.city.casefold(), mode), set()).add(identity)
    selected, evidence = [], []
    for edge in approved:
        mode = edge.mode.upper()
        if mode == 'FLIGHT':
            selected.append(edge)
            continue
        starts = identities.get((edge.origin.casefold(), mode), ())
        ends = identities.get((edge.destination.casefold(), mode), ())
        matched = False
        # Explicitly bounded fanout. Ambiguous city mappings fail closed.
        if len(starts) != 1 or len(ends) != 1:
            continue
        start, end = next(iter(starts)), next(iter(ends))
        paths = graph.find(start, end, max_hops=max_hops,
                           max_changes=0, max_results=1)
        if paths:
            selected.append(edge)
            evidence.append(ResearchEvidence(mode, start, end, paths[0].service_ids))
            matched = True
    topology, candidates, result = search_with_topology_source(
        tuple(selected), origin=origin, destination=destination,
        journey_date=journey_date, registry=config.registry,
        guard=config.guard, source=None, enable_source=False,
        flight_search=config.flight_search, bus_search=config.bus_search,
        rail_search=config.rail_search,
        allow_live_flights=config.allow_live_flights,
        max_queries=min(config.max_queries, 6),
        max_executions=min(config.max_executions, 6),
        max_results=max_results, preferences=preferences)
    return ResearchBackedResult(tuple(evidence), len(approved)-len(selected),
                                topology, candidates, result)
