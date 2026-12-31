"""Bounded, offline railway research JSON to independent SQLite staging.

This data is STATIC_UNVERIFIED: not a live timetable, fare or availability.
"""
import json
import os
import re
import sqlite3
from pathlib import Path

_CODE = re.compile(r'^[A-Z0-9-]{2,12}$')
_TRAIN = re.compile(r'^[0-9]{4,6}$')
_TIME = re.compile(r'^(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?$')


def iter_json_array(path, *, chunk_chars=65536, max_object_chars=2_000_000):
    """Yield JSON array elements without loading the whole file into RAM."""
    if type(chunk_chars) is not int or not 1024 <= chunk_chars <= 1_048_576:
        raise ValueError('Invalid chunk size')
    if type(max_object_chars) is not int or max_object_chars < chunk_chars:
        raise ValueError('Invalid object limit')
    decoder = json.JSONDecoder()
    with Path(path).open('r', encoding='utf-8-sig') as source:
        buffer = ''
        eof = False
        def refill():
            nonlocal buffer, eof
            chunk = source.read(chunk_chars)
            if not chunk:
                eof = True
            else:
                buffer += chunk
        def skip():
            nonlocal buffer
            while True:
                buffer = buffer.lstrip()
                if buffer or eof:
                    return
                refill()
        skip()
        if not buffer:
            raise ValueError('Empty JSON input')
        if buffer[0] != '[':
            raise ValueError('Expected JSON array')
        buffer = buffer[1:]
        first = True
        while True:
            skip()
            if not buffer:
                raise ValueError('Unterminated JSON array')
            if buffer[0] == ']':
                buffer = buffer[1:]
                break
            if not first:
                if buffer[0] != ',':
                    raise ValueError('Expected array comma')
                buffer = buffer[1:]
                skip()
                if not buffer or buffer[0] == ']':
                    raise ValueError('Trailing comma or incomplete JSON')
            first = False
            while True:
                try:
                    value, end = decoder.raw_decode(buffer)
                    buffer = buffer[end:]
                    yield value
                    break
                except json.JSONDecodeError as exc:
                    if eof:
                        raise ValueError('Malformed JSON array item') from exc
                    if len(buffer) > max_object_chars:
                        raise ValueError('JSON object exceeds memory limit')
                    refill()
        skip()
        if buffer or not eof:
            if buffer.strip() or source.read(1).strip():
                raise ValueError('Trailing JSON data')


def _code(value):
    if not isinstance(value, str):
        return None
    code = value.strip().upper()
    return code if _CODE.fullmatch(code) else None


def _time(value):
    return value is None or (isinstance(value, str) and bool(_TIME.fullmatch(value)))


def stage_sqlite_streaming(directory):
    directory = Path(directory)
    target = directory / 'rail_research.sqlite'
    temporary = directory / 'rail_research.sqlite.tmp'
    if target.exists() or temporary.exists():
        raise RuntimeError('Existing or incomplete railway staging DB; refusing overwrite')
    for name in ('stations.json', 'trains.json'):
        if not (directory / name).is_file():
            raise ValueError('Missing research JSON: ' + name)
    db = sqlite3.connect(temporary)
    try:
        db.executescript("""CREATE TABLE stations(code TEXT PRIMARY KEY, name TEXT, state TEXT,
                          latitude REAL, longitude REAL);
            CREATE TABLE trains(number TEXT PRIMARY KEY, name TEXT, running_days TEXT);
            CREATE TABLE train_stops(train_number TEXT NOT NULL, sequence INTEGER NOT NULL,
                          station_code TEXT NOT NULL, arrival TEXT, departure TEXT,
                          journey_day INTEGER, PRIMARY KEY(train_number, sequence));
            CREATE INDEX ix_stops_station ON train_stops(station_code);""")
        stations = 0
        for row in iter_json_array(directory / 'stations.json'):
            if not isinstance(row, dict):
                continue
            code = _code(row.get('code'))
            if not code:
                continue
            coords = row.get('coordinates') or {}
            if not isinstance(coords, dict):
                coords = {}
            lat, lon = coords.get('latitude'), coords.get('longitude')
            if not isinstance(lat, (int, float)) or not -90 <= lat <= 90:
                lat = None
            if not isinstance(lon, (int, float)) or not -180 <= lon <= 180:
                lon = None
            cur = db.execute('INSERT OR IGNORE INTO stations VALUES (?,?,?,?,?)',
                             (code, row.get('name'), row.get('state'), lat, lon))
            stations += cur.rowcount
        if not stations:
            raise ValueError('No valid railway stations')
        train_count = stop_count = rejected = 0
        for row in iter_json_array(directory / 'trains.json'):
            if not isinstance(row, dict):
                rejected += 1
                continue
            number = str(row.get('trainNumber') or '').strip()
            route = row.get('completeOrderedRoute')
            days = row.get('runningDays')
            if not _TRAIN.fullmatch(number) or not isinstance(route, list) or len(route) < 2 or len(route) > 250 or not isinstance(days, dict):
                rejected += 1
                continue
            ordered = []
            last_seq = 0
            valid = True
            for stop in route:
                if not isinstance(stop, dict):
                    valid = False
                    break
                seq, code = stop.get('sequence'), _code(stop.get('stationCode'))
                day = stop.get('journeyDay')
                if (type(seq) is not int or seq <= last_seq or not code or
                    (day is not None and (type(day) is not int or not 1 <= day <= 30)) or
                    not _time(stop.get('arrivalTime')) or not _time(stop.get('departureTime'))):
                    valid = False
                    break
                if db.execute('SELECT 1 FROM stations WHERE code=?', (code,)).fetchone() is None:
                    valid = False
                    break
                ordered.append((number, seq, code, stop.get('arrivalTime'), stop.get('departureTime'), day))
                last_seq = seq
            if not valid or len({item[2] for item in ordered}) < 2:
                rejected += 1
                continue
            try:
                db.execute('INSERT INTO trains VALUES (?,?,?)',
                           (number, row.get('trainName'), json.dumps(days, sort_keys=True)))
            except sqlite3.IntegrityError:
                rejected += 1
                continue
            db.executemany('INSERT INTO train_stops VALUES (?,?,?,?,?,?)', ordered)
            train_count += 1
            stop_count += len(ordered)
        if not train_count:
            raise ValueError('No valid railway services')
        db.commit()
        db.close()
        # Exclusive hard-link publication never overwrites a concurrently created target.
        os.link(temporary, target)
        temporary.unlink()
        return {'stations': stations, 'trains': train_count,
                'train_stops': stop_count, 'rejected_trains': rejected}
    except Exception:
        db.close()
        temporary.unlink(missing_ok=True)
        raise
