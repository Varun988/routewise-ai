"""Fail-closed compiler of explicitly reviewed V2 mappings.

Static datasets verify identifiers only; they do not verify provider inventory,
AbhiBus boarding codes, current schedules, fares, or availability.
"""
import json
from pathlib import Path
import sqlite3


def _read(path):
    file = Path(path)
    if not file.is_file() or file.stat().st_size > 1_000_000:
        raise ValueError('Missing or oversized JSON')
    value = json.loads(file.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('Expected JSON object')
    return value


def _connect(path):
    file = Path(path)
    if not file.is_file():
        raise ValueError('Research evidence database missing: ' + str(file))
    db = sqlite3.connect(file.resolve().as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    return db


def _exists(db, sql, values):
    return db.execute(sql, values).fetchone() is not None


def verify_stop(stop, rail_db, airbus_db, reviewed_bus=None):
    """Return loader-compatible Stop fields only after exact evidence checks."""
    if not isinstance(stop, dict) or stop.get('reviewed') is not True:
        raise ValueError('Every stop must be explicitly reviewed')
    fields = ('stop_id', 'city', 'mode', 'provider_code', 'label')
    if any(not isinstance(stop.get(k), str) or not stop[k].strip() for k in fields):
        raise ValueError('Missing reviewed stop identity')
    mode = stop['mode'].upper()
    if mode != stop['mode'] or mode not in ('TRAIN', 'BUS', 'FLIGHT'):
        raise ValueError('Invalid reviewed mode')
    evidence = stop.get('evidence')
    if not isinstance(evidence, dict):
        raise ValueError('Explicit evidence required')
    code = stop['provider_code']
    if mode == 'TRAIN':
        if evidence.get('station_code') != code:
            raise ValueError('Rail station evidence/code mismatch')
        if not _exists(rail_db, 'SELECT 1 FROM stations WHERE code=? LIMIT 1', (code,)):
            raise ValueError('Rail station not found in research data: ' + code)
    elif mode == 'FLIGHT':
        if evidence.get('iata') != code:
            raise ValueError('Airport IATA evidence/code mismatch')
        if not _exists(airbus_db, 'SELECT 1 FROM airports WHERE iata=? LIMIT 1', (code,)):
            raise ValueError('Airport IATA not found in research data: ' + code)
    else:
        feed, stop_ref = evidence.get('feed'), evidence.get('stop_id')
        if not isinstance(feed, str) or not isinstance(stop_ref, str):
            raise ValueError('Bus feed and GTFS stop_id required')
        if not _exists(airbus_db, 'SELECT 1 FROM bus_stops WHERE feed=? AND stop_id=? LIMIT 1', (feed, stop_ref)):
            raise ValueError('Bus research stop not found')
        if reviewed_bus is None:
            raise ValueError('Reviewed AbhiBus point mapping required for BUS')
        points = reviewed_bus.get('point_mappings', [])
        if not any(isinstance(p, dict) and p.get('stop_id') == stop['stop_id'] and
                   str(p.get('city', '')).casefold() == stop['city'].casefold() for p in points):
            raise ValueError('Bus stop absent from reviewed AbhiBus point mappings')
    return {key: stop[key] for key in fields}


def suggest_city(city, rail_path, airbus_path, limit=12):
    """Read-only name evidence, NOT a city/provider mapping or approved stop."""
    if not isinstance(city, str) or not 2 <= len(city.strip()) <= 60:
        raise ValueError('Invalid city')
    if not 1 <= limit <= 25:
        raise ValueError('Invalid result cap')
    token = '%' + city.strip().replace('%', '').replace('_', '') + '%'
    with _connect(rail_path) as rail, _connect(airbus_path) as airbus:
        rail_rows = rail.execute('SELECT code,name,state FROM stations WHERE name LIKE ? LIMIT ?', (token,limit)).fetchall()
        airport_rows = airbus.execute('SELECT iata,name,municipality FROM airports WHERE municipality LIKE ? AND iata IS NOT NULL LIMIT ?', (token,limit)).fetchall()
        bus_rows = airbus.execute('SELECT feed,stop_id,name FROM bus_stops WHERE name LIKE ? LIMIT ?', (token,limit)).fetchall()
    return {'city_query': city, 'status': 'UNVERIFIED_RESEARCH_EVIDENCE',
            'rail': rail_rows, 'airports': airport_rows, 'bus_stops': bus_rows,
            'warning': 'Names are not reliable city mappings; review exact identifiers and provider authorization.'}


def compile_reviewed(base_path, manifest_path, output_path, rail_path, airbus_path, bus_config_path=None):
    """Create a separate V2 config; never overwrite the existing reviewed base."""
    base = _read(base_path)
    manifest = _read(manifest_path)
    if set(base) != {'version','stops','edges','transfers'}:
        raise ValueError('Unexpected base V2 schema')
    if set(manifest) != {'stops','edges'} or not all(isinstance(manifest[k],list) for k in ('stops','edges')):
        raise ValueError('Manifest must contain only stops and edges lists')
    if len(manifest['stops']) > 1000 or len(manifest['edges']) > 5000:
        raise ValueError('Review batch too large')
    bus = _read(bus_config_path) if bus_config_path else None
    with _connect(rail_path) as rail, _connect(airbus_path) as airbus:
        added_stops = [verify_stop(s,rail,airbus,bus) for s in manifest['stops']]
    added_edges = []
    for edge in manifest['edges']:
        if not isinstance(edge,dict) or edge.get('reviewed') is not True:
            raise ValueError('Every edge must be explicitly reviewed')
        raw = {k:v for k,v in edge.items() if k != 'reviewed'}
        if raw.get('mode') not in ('TRAIN','BUS','FLIGHT'):
            raise ValueError('Invalid reviewed edge mode')
        if not isinstance(raw.get('origin'),str) or not isinstance(raw.get('destination'),str):
            raise ValueError('Reviewed edge cities required')
        # Exact NetworkEdge schema is validated by the existing V2 loader below.
        added_edges.append(raw)
    result = {'version': base['version'],
              'stops': [*base['stops'],*added_stops],
              'edges': [*base['edges'],*added_edges],
              'transfers': list(base['transfers'])}
    output = Path(output_path).resolve()
    if output.exists() or output == Path(base_path).resolve() or output == Path(manifest_path).resolve():
        raise ValueError('Output must be a new file, never an existing config')
    output.parent.mkdir(parents=True,exist_ok=True)
    temp = output.with_name(output.name + '.tmp')
    if temp.exists():
        raise ValueError('Temporary output already exists')
    try:
        temp.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        from routewise.api.v2_config import load_v2_config
        load_v2_config(temp)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
    return {'output': str(output), 'added_stops':len(added_stops), 'added_edges':len(added_edges),
            'reviewed_only':True, 'live_verified':False}
