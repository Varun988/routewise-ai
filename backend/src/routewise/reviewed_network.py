"""Build and audit a curated RouteWise city graph from reviewed CSV evidence.

Inputs must be operator-reviewed. An edge is a discovery hint, never proof of a
service or price on the requested date. No local transport is represented.
"""
import csv
import json
from collections import Counter
from pathlib import Path
from .curated_network_manifest import load_curated_network
from .api.v2 import V2Config
from .provider_guard import ProviderGuard, GuardPolicy
from .graph_discovery import discover_paths

STOP_FIELDS = ('stop_id', 'city', 'mode', 'provider_code', 'label')
EDGE_FIELDS = ('origin', 'destination', 'mode', 'estimated_fare_paise',
               'estimated_duration_minutes', 'evidence_source', 'reviewed_at')


def _read_csv(path, fields, max_rows):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError('Missing or oversized reviewed CSV')
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or any(field not in reader.fieldnames for field in fields):
            raise ValueError('Missing required CSV columns')
        result = []
        for row in reader:
            if len(result) >= max_rows:
                raise ValueError('Reviewed CSV exceeds row limit')
            if any(not isinstance(row.get(field), str) or not row[field].strip() for field in fields):
                raise ValueError('Blank reviewed CSV field')
            result.append({field: row[field].strip() for field in fields})
    if not result:
        raise ValueError('Reviewed CSV is empty')
    return result


def build_manifest(stops_csv, edges_csv, output_json, *, version):
    if not isinstance(version, str) or not version.strip():
        raise ValueError('Manifest version required')
    stops = _read_csv(stops_csv, STOP_FIELDS, 1000)
    rows = _read_csv(edges_csv, EDGE_FIELDS, 5000)
    edges = []
    for row in rows:
        try:
            fare = int(row['estimated_fare_paise'])
            duration = int(row['estimated_duration_minutes'])
        except ValueError as exc:
            raise ValueError('Non-integer reviewed edge estimate') from exc
        if fare < 0 or duration <= 0:
            raise ValueError('Invalid reviewed edge estimate')
        edges.append({
            'origin': row['origin'], 'destination': row['destination'],
            'mode': row['mode'], 'estimated_fare_paise': fare,
            'estimated_duration_minutes': duration,
        })
    # Validate against the actual RouteWise loader before writing output.
    data = {'version': version.strip(), 'stops': stops, 'edges': edges,
            'edge_evidence': [{'source': row['evidence_source'], 'reviewed_at': row['reviewed_at']}
                              for row in rows]}
    output = Path(output_json)
    if output.exists():
        raise ValueError('Refusing to overwrite existing network manifest')
    # Write temporarily in same directory, validate, then rename.
    temp = output.with_name(output.name + '.pending')
    if temp.exists():
        raise ValueError('Pending manifest exists')
    try:
        temp.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
        load_curated_network(temp)
        temp.replace(output)
    finally:
        if temp.exists():
            temp.unlink()
    return {'stops': len(stops), 'edges': len(edges),
            'evidence_rows': len(rows), 'manifest': str(output)}


def audit_manifest(path, origin=None, destination=None, *, max_legs=4):
    edges, registry = load_curated_network(path)
    summary = {
        'version': registry.version,
        'cities': sorted({stop.city for stop in registry.stops}),
        'stop_count': len(registry.stops),
        'edge_count': len(edges),
        'modes': dict(Counter(edge.mode.upper() for edge in edges)),
        'note': 'Topology hints only. No service, fare or availability is verified.',
    }
    if origin is not None or destination is not None:
        if not origin or not destination:
            raise ValueError('Both origin and destination required')
        source, target = registry.city(origin), registry.city(destination)
        result = discover_paths(edges, source, target, max_legs=max_legs,
                                max_results=10, max_expansions=5000)
        summary['candidate_city_paths'] = [list(path.cities) for path in result.paths]
        summary['graph_truncated'] = result.truncated
    return summary


def make_disabled_v2_config(manifest_path):
    """Explicitly disabled provider access until trusted adapters are bound."""
    edges, registry = load_curated_network(manifest_path)
    guard = ProviderGuard({name: GuardPolicy() for name in ('kiwi', 'bus', 'rail')},
                          enabled=False)
    return V2Config(tuple(edges), registry, guard)
