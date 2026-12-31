#!/usr/bin/env python3
"""Download public railway JSON into RouteWise staging, never live inventory.

Usage: python fetch_routewise_public_rail.py --download --accept-source-review
Run from backend root. Review repository licence and data provenance first.
No existing SQLite DB or application files are changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from urllib.request import Request, urlopen

BASE = 'https://raw.githubusercontent.com/prasenjit-27/Indian-Railway-Data/main/'
FILES = {'stations.json': 8_000_000, 'trains.json': 140_000_000, 'LICENSE': 100_000}
OUT = Path('data/external/railway_community')


def download(name, maximum, dest):
    if dest.exists():
        raise RuntimeError(f'Refusing to overwrite {dest}; inspect existing snapshot first')
    request = Request(BASE + name, headers={'User-Agent': 'RouteWise-research-import/1.0'})
    tmp = dest.with_suffix(dest.suffix + '.part')
    if tmp.exists():
        raise RuntimeError(f'Incomplete prior download exists: {tmp}')
    digest = hashlib.sha256()
    total = 0
    try:
        with urlopen(request, timeout=30) as response, tmp.open('xb') as output:
            if response.geturl().split('/')[2] not in ('raw.githubusercontent.com',):
                raise RuntimeError('Unexpected redirect host')
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > maximum:
                    raise RuntimeError(f'{name} exceeded download limit')
                output.write(chunk)
                digest.update(chunk)
        tmp.rename(dest)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {'url': BASE + name, 'bytes': total, 'sha256': digest.hexdigest()}


def stage_sqlite(directory):
    """Build an independent research database, not RouteWise's production graph."""
    target = directory / 'rail_research.sqlite'
    if target.exists():
        raise RuntimeError('Refusing to overwrite staging SQLite')
    stations = json.loads((directory / 'stations.json').read_text(encoding='utf-8'))
    trains = json.loads((directory / 'trains.json').read_text(encoding='utf-8'))
    if not isinstance(stations, list) or not isinstance(trains, list):
        raise ValueError('Unexpected JSON schema')
    db = sqlite3.connect(target)
    try:
        db.executescript("""
            CREATE TABLE stations(code TEXT PRIMARY KEY, name TEXT, state TEXT,
                                  latitude REAL, longitude REAL);
            CREATE TABLE trains(number TEXT PRIMARY KEY, name TEXT, running_days TEXT);
            CREATE TABLE train_stops(train_number TEXT NOT NULL, sequence INTEGER NOT NULL,
                                     station_code TEXT NOT NULL, arrival TEXT, departure TEXT,
                                     journey_day INTEGER,
                                     PRIMARY KEY(train_number, sequence));
            CREATE INDEX ix_stops_station ON train_stops(station_code);
        """)
        for row in stations:
            if not isinstance(row, dict):
                continue
            code = row.get('code')
            if not isinstance(code, str) or not code.strip():
                continue
            coordinates = row.get('coordinates') or {}
            db.execute('INSERT OR IGNORE INTO stations VALUES (?,?,?,?,?)',
                       (code.strip().upper(), row.get('name'), row.get('state'),
                        coordinates.get('latitude'), coordinates.get('longitude')))
        for row in trains:
            if not isinstance(row, dict):
                continue
            number = str(row.get('trainNumber') or '').strip()
            if not number:
                continue
            db.execute('INSERT OR IGNORE INTO trains VALUES (?,?,?)',
                       (number, row.get('trainName'), json.dumps(row.get('runningDays'))))
            for stop in row.get('completeOrderedRoute') or []:
                if not isinstance(stop, dict):
                    continue
                seq, code = stop.get('sequence'), stop.get('stationCode')
                if type(seq) is not int or not isinstance(code, str) or not code.strip():
                    continue
                db.execute('INSERT OR IGNORE INTO train_stops VALUES (?,?,?,?,?,?)',
                           (number, seq, code.strip().upper(), stop.get('arrivalTime'),
                            stop.get('departureTime'), stop.get('journeyDay')))
        db.commit()
        return {name: db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
                for name in ('stations', 'trains', 'train_stops')}
    except Exception:
        db.close()
        target.unlink(missing_ok=True)
        raise
    finally:
        try:
            db.close()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--accept-source-review', action='store_true',
                        help='Confirm you reviewed source terms and provenance')
    args = parser.parse_args()
    if not args.download:
        print('Source:', BASE)
        print('Destination:', OUT)
        print('Files:', ', '.join(FILES))
        print('No network requests made. Add --download --accept-source-review to proceed.')
        return
    if not args.accept_source_review:
        parser.error('Review source licence/provenance, then pass --accept-source-review')
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit('Staging directory already contains files; refusing to overwrite')
    OUT.mkdir(parents=True, exist_ok=True)
    evidence = {}
    for name, maximum in FILES.items():
        print('Downloading', name, flush=True)
        evidence[name] = download(name, maximum, OUT / name)
    counts = stage_sqlite(OUT)
    report = {'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
              'source_repository': 'https://github.com/prasenjit-27/Indian-Railway-Data',
              'status': 'RESEARCH_ONLY_UNVERIFIED', 'files': evidence,
              'sqlite_counts': counts,
              'warnings': ['Public repository is not proof of underlying data rights.',
                           'Train schedules and station identities require independent validation.',
                           'No fare, seat availability, or live inventory was imported.']}
    (OUT / 'provenance.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    print('Production data/routewise_graph.sqlite was NOT modified.')

if __name__ == '__main__':
    main()
