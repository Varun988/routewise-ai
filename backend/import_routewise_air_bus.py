#!/usr/bin/env python3
"""Stage Indian airports and selected GTFS bus feeds without modifying RouteWise production DB.
Run in backend: python import_routewise_air_bus.py --airports --list-bus
Then: python import_routewise_air_bus.py --airports --bus-feed-id <id> --acknowledge-terms
"""
import argparse
import csv
import hashlib
import io
import json
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path('data/external/multimodal_research')
AIR_URL = 'https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv'
CAT_URL = 'https://raw.githubusercontent.com/reclaimchennai/India_GTFS/main/feeds.json'
GTFS_ROOT = 'https://raw.githubusercontent.com/reclaimchennai/India_GTFS/main/'


def get(url, max_bytes):
    if urlparse(url).scheme != 'https' or urlparse(url).hostname not in {
        'raw.githubusercontent.com', 'maps.reclaim.city'}:
        raise ValueError('Unapproved download host')
    req = Request(url, headers={'User-Agent': 'RouteWise-research/1.0'})
    h = hashlib.sha256()
    chunks, size = [], 0
    with urlopen(req, timeout=45) as response:
        if urlparse(response.geturl()).hostname not in {'raw.githubusercontent.com', 'maps.reclaim.city'}:
            raise ValueError('Unexpected redirect')
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                raise ValueError('Download exceeds safety limit')
            chunks.append(chunk)
            h.update(chunk)
    return b''.join(chunks), {'url': url, 'bytes': size, 'sha256': h.hexdigest()}


def catalog():
    data, meta = get(CAT_URL, 2_000_000)
    obj = json.loads(data)
    feeds = obj['feeds'] if isinstance(obj, dict) else obj
    if not isinstance(feeds, list):
        raise ValueError('Invalid feed catalog')
    return feeds, meta


def airport_import(db, evidence):
    raw, meta = get(AIR_URL, 25_000_000)
    rows = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    needed = {'ident', 'name', 'iso_country', 'iata_code', 'latitude_deg', 'longitude_deg'}
    if not needed.issubset(rows.fieldnames or []):
        raise ValueError('Airport CSV schema changed')
    count = 0
    for r in rows:
        if r['iso_country'] != 'IN':
            continue
        try:
            lat, lon = float(r['latitude_deg']), float(r['longitude_deg'])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
        except (ValueError, TypeError):
            continue
        db.execute('INSERT OR REPLACE INTO airports VALUES (?,?,?,?,?,?,?,?)',
                   (r['ident'], r['name'], r['iata_code'] or None,
                    r.get('municipality'), r.get('type'), r.get('scheduled_service'), lat, lon))
        count += 1
    evidence['airports'] = dict(meta, count=count, status='LOCATION_REFERENCE_ONLY')


def gtfs_rows(z, filename, required):
    if filename not in z.namelist():
        raise ValueError(f'Missing GTFS file: {filename}')
    reader = csv.DictReader(io.TextIOWrapper(z.open(filename), encoding='utf-8-sig'))
    if not set(required).issubset(reader.fieldnames or []):
        raise ValueError(f'Invalid {filename} columns')
    return reader


def bus_import(db, feed, evidence, max_mb):
    fid = str(feed['id'])
    path = feed.get('path')
    if not path or not path.endswith('.zip') or '..' in Path(path).parts:
        raise ValueError(f'Feed {fid} has no safe repository zip path')
    url = GTFS_ROOT + path
    raw, meta = get(url, max_mb * 1024 * 1024)
    if feed.get('sha256') and hashlib.sha256(raw).hexdigest().lower() != feed['sha256'].lower():
        raise ValueError(f'Checksum mismatch for {fid}')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for entry in z.infolist():
            if entry.file_size > 200_000_000:
                raise ValueError('Oversized uncompressed GTFS member')
        stops = list(gtfs_rows(z, 'stops.txt', ['stop_id', 'stop_name']))
        routes = list(gtfs_rows(z, 'routes.txt', ['route_id']))
        trips = list(gtfs_rows(z, 'trips.txt', ['route_id', 'service_id', 'trip_id']))
        if len(stops) > 100_000 or len(routes) > 50_000 or len(trips) > 150_000:
            raise ValueError('GTFS row limit exceeded')
        stop_ids = {r['stop_id'] for r in stops}
        route_ids = {r['route_id'] for r in routes}
        trip_ids = {r['trip_id'] for r in trips}
        for r in stops:
            db.execute('INSERT OR IGNORE INTO bus_stops VALUES (?,?,?,?,?)',
                       (fid, r['stop_id'], r['stop_name'], r.get('stop_lat'), r.get('stop_lon')))
        for r in routes:
            db.execute('INSERT OR IGNORE INTO bus_routes VALUES (?,?,?,?)',
                       (fid, r['route_id'], r.get('route_short_name'), r.get('route_long_name')))
        for r in trips:
            if r['route_id'] in route_ids:
                db.execute('INSERT OR IGNORE INTO bus_trips VALUES (?,?,?,?)',
                           (fid, r['trip_id'], r['route_id'], r['service_id']))
        n = 0
        for r in gtfs_rows(z, 'stop_times.txt', ['trip_id', 'stop_id', 'stop_sequence']):
            if r['trip_id'] not in trip_ids or r['stop_id'] not in stop_ids:
                continue
            try:
                seq = int(r['stop_sequence'])
            except ValueError:
                continue
            db.execute('INSERT OR IGNORE INTO bus_stop_times VALUES (?,?,?,?,?,?)',
                       (fid, r['trip_id'], seq, r['stop_id'], r.get('arrival_time'), r.get('departure_time')))
            n += 1
            if n > 2_000_000:
                raise ValueError('GTFS stop time row limit exceeded')
    evidence[fid] = dict(meta, counts={'stops':len(stops),'routes':len(routes),'trips':len(trips),'stop_times':n},
                         source=feed.get('source'), service_start=feed.get('service_start'),
                         service_end=feed.get('service_end'), status='STATIC_UNVERIFIED')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--airports', action='store_true')
    ap.add_argument('--list-bus', action='store_true')
    ap.add_argument('--bus-feed-id', action='append', default=[])
    ap.add_argument('--acknowledge-terms', action='store_true')
    ap.add_argument('--max-feed-mb', type=int, default=30)
    args = ap.parse_args()
    feeds = []
    cat_meta = None
    if args.list_bus or args.bus_feed_id:
        feeds, cat_meta = catalog()
    if args.list_bus:
        for f in feeds:
            if 'bus' in (f.get('modes') or []) and f.get('path'):
                print(f"{f.get('id'):22} {str(f.get('state')):20} {str(f.get('name'))[:42]:42} "
                      f"licence={str((f.get('source') or {}).get('licence') or 'UNSTATED')}")
    if not args.airports and not args.bus_feed_id:
        return
    if not args.acknowledge_terms:
        ap.error('Review the source/feed-specific licence and pass --acknowledge-terms')
    if not 1 <= args.max_feed_mb <= 100:
        ap.error('--max-feed-mb must be between 1 and 100')
    ROOT.mkdir(parents=True, exist_ok=True)
    dbpath = ROOT / 'air_bus_research.sqlite'
    if dbpath.exists():
        ap.error('Staging database exists. Refusing overwrite; archive/remove it deliberately first.')
    chosen = []
    for fid in args.bus_feed_id:
        found = [f for f in feeds if f.get('id') == fid and 'bus' in (f.get('modes') or [])]
        if len(found) != 1:
            ap.error(f'Unknown or non-bus feed: {fid}')
        chosen.append(found[0])
    evidence = {'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
                'status':'RESEARCH_ONLY_NOT_LIVE', 'catalog':cat_meta, 'sources':{}}
    db = sqlite3.connect(dbpath)
    try:
        db.executescript("""
        CREATE TABLE airports(ident TEXT PRIMARY KEY, name TEXT, iata TEXT, municipality TEXT,
          type TEXT, scheduled_service TEXT, latitude REAL, longitude REAL);
        CREATE TABLE bus_stops(feed TEXT, stop_id TEXT, name TEXT, latitude TEXT, longitude TEXT,
          PRIMARY KEY(feed,stop_id));
        CREATE TABLE bus_routes(feed TEXT, route_id TEXT, short_name TEXT, long_name TEXT,
          PRIMARY KEY(feed,route_id));
        CREATE TABLE bus_trips(feed TEXT, trip_id TEXT, route_id TEXT, service_id TEXT,
          PRIMARY KEY(feed,trip_id));
        CREATE TABLE bus_stop_times(feed TEXT, trip_id TEXT, sequence INTEGER, stop_id TEXT,
          arrival TEXT, departure TEXT, PRIMARY KEY(feed,trip_id,sequence));
        CREATE INDEX ix_bus_stop ON bus_stop_times(feed,stop_id);
        """)
        if args.airports:
            airport_import(db, evidence['sources'])
        for f in chosen:
            print('Importing bus feed:', f['id'], flush=True)
            bus_import(db, f, evidence['sources'], args.max_feed_mb)
        db.commit()
    except Exception:
        db.close()
        dbpath.unlink(missing_ok=True)
        raise
    finally:
        db.close()
    (ROOT / 'provenance.json').write_text(json.dumps(evidence, indent=2) + '\n')
    print(json.dumps(evidence, indent=2))
    print('Production routewise_graph.sqlite NOT modified.')

if __name__ == '__main__':
    main()
