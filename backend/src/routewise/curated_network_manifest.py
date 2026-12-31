"""Explicit, trusted city-network JSON loader; no inferred services or fares.

This file only loads operator-curated graph hints and stop identities. A graph
edge does NOT prove service availability. Do not load untrusted user uploads.
"""
import json
from pathlib import Path
from .graph_discovery import NetworkEdge
from .location_registry import LocationRegistry, Stop


def load_curated_network(path):
    """Return (edges, registry) from a reviewed JSON manifest.

    Format: {"version": str, "stops": [{stop_id,city,mode,provider_code,label}],
             "edges": [{origin,destination,mode,estimated_fare_paise,
                        estimated_duration_minutes}], "aliases": {alias: city}}
    No transfers are loaded: local transportation is out of scope.
    """
    file = Path(path)
    if not file.is_file() or file.stat().st_size > 1_000_000:
        raise ValueError('Missing or oversized curated network manifest')
    data = json.loads(file.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not isinstance(data.get('stops'), list) or not isinstance(data.get('edges'), list):
        raise ValueError('Invalid curated network schema')
    if not 1 <= len(data['stops']) <= 1000 or not 1 <= len(data['edges']) <= 5000:
        raise ValueError('Invalid curated network size')
    stops = tuple(Stop(**x) for x in data['stops'])
    edges = tuple(NetworkEdge(**x) for x in data['edges'])
    registry = LocationRegistry(data['version'], stops, aliases=data.get('aliases', {}))
    cities = {s.city.casefold() for s in registry.stops}
    if any(e.origin.casefold() not in cities or e.destination.casefold() not in cities for e in edges):
        raise ValueError('Graph edge references unregistered city')
    # Ensure every graph edge has a supported origin and destination stop for its mode.
    for edge in edges:
        mode = edge.mode.upper()
        if not any(s.city.casefold() == edge.origin.casefold() and s.mode == mode for s in stops):
            raise ValueError('Missing origin stop for graph edge')
        if not any(s.city.casefold() == edge.destination.casefold() and s.mode == mode for s in stops):
            raise ValueError('Missing destination stop for graph edge')
    return edges, registry
