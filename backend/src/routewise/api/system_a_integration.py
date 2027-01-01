"""Optional System A reviewed-edge evidence filter for V2."""
from routewise.core.config import get_settings
import os
from pathlib import Path
from routewise.research_graph_adapter import ResearchGraph
from routewise.provider_topology_discovery import search_with_topology_source


def search_with_system_a(edges, *, registry, guard, origin, destination,
                         journey_date, system_a_db=None, **kwargs):
    if system_a_db is None:
        # Bound reviewed complete paths before any provider execution.
        from routewise.reviewed_shortlist_bridge import shortlist_reviewed_edges
        from routewise.journey_preferences import TravelPreferences
        shortlist = shortlist_reviewed_edges(edges, origin, destination,
            kwargs.get('preferences') or TravelPreferences())
        topology, candidates, result = search_with_topology_source(
            shortlist.edges, registry=registry, guard=guard,
            origin=origin, destination=destination, journey_date=journey_date, **kwargs)
        if shortlist.truncated:
            from dataclasses import replace
            result = replace(result, warnings=tuple(dict.fromkeys(
                (*result.warnings, 'REVIEWED_CANDIDATES_TRUNCATED'))), complete=False)
        return topology, candidates, result
    # Bound evidence checks to graph-discovered complete paths.
    from routewise.candidate_discovery import discover_candidate_network
    from routewise.journey_preferences import TravelPreferences
    prefs = kwargs.get('preferences') or TravelPreferences()
    shortlisted = discover_candidate_network(
        tuple(edges), origin, destination, optimize=prefs.priority,
        max_legs=prefs.max_transfers + 1, max_expansions=5000,
        max_paths=10, max_candidates=30,
        allowed_modes=tuple(m.value for m in prefs.allowed_modes))
    graph = ResearchGraph(system_a_db)
    reviewed = []
    for edge in shortlisted.edges:
        mode = edge.mode.upper()
        if mode == 'FLIGHT':
            reviewed.append(edge)
            continue
        if mode not in ('TRAIN', 'BUS'):
            continue
        try:
            a = registry.resolve_unique(edge.origin, mode).provider_code
            b = registry.resolve_unique(edge.destination, mode).provider_code
            if mode == 'TRAIN':
                a, b = 'rail:' + a, 'rail:' + b
            elif not (a.startswith('bus:') and b.startswith('bus:')):
                continue
            if graph.find(a, b, max_hops=200, max_changes=0, max_results=1):
                reviewed.append(edge)
        except ValueError:
            continue
    topology, candidates, result = search_with_topology_source(
        tuple(reviewed), registry=registry, guard=guard, origin=origin,
        destination=destination, journey_date=journey_date, **kwargs)
    if shortlisted.truncated:
        from dataclasses import replace
        result = replace(result,
            warnings=tuple(dict.fromkeys((*result.warnings, 'SYSTEM_A_CANDIDATES_TRUNCATED'))),
            complete=False)
    return topology, candidates, result


def configure_system_a(app):
    path = get_settings().routewise_system_a_db
    if path:
        if not Path(path).is_file():
            raise ValueError('Configured System A database missing')
        app.state.routewise_system_a_db = path
    return bool(path)
