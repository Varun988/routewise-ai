'''Compile a conservative passenger-stop research graph, not bookable inventory.

Origin and destination require explicit departure/arrival times. Intermediate
stops require positive same-day scheduled dwell (1..180 minutes). These are
POTENTIAL passenger stops only; boarding permission remains unverified.
'''
import argparse
import json
import os
import sqlite3
from datetime import datetime
from itertools import groupby
from pathlib import Path


def dwell_minutes(arrival, departure):
    if not isinstance(arrival, str) or not isinstance(departure, str):
        return None
    try:
        a = datetime.strptime(arrival, '%H:%M:%S')
        d = datetime.strptime(departure, '%H:%M:%S')
    except ValueError:
        return None
    minutes = int((d - a).total_seconds() / 60)
    # Negative and overnight dwell require stronger evidence, so fail closed.
    return minutes if 1 <= minutes <= 180 else None


def classify_service(rows):
    # Return classified rows and eligible indices.
    rows = list(rows)
    result = []
    eligible = []
    if len(rows) < 2:
        return result, eligible
    prev_seq = 0
    for i, (seq, code, arrival, departure) in enumerate(rows):
        if type(seq) is not int or seq <= prev_seq or not isinstance(code, str) or not code:
            return [], []
        prev_seq = seq
        if i == 0:
            status = 'ORIGIN_UNVERIFIED' if isinstance(departure, str) and departure else 'AMBIGUOUS'
        elif i == len(rows)-1:
            status = 'DESTINATION_UNVERIFIED' if isinstance(arrival, str) and arrival else 'AMBIGUOUS'
        else:
            status = 'POTENTIAL_STOP_UNVERIFIED' if dwell_minutes(arrival, departure) is not None else 'PASS_THROUGH_OR_AMBIGUOUS'
        result.append((seq, code, status, dwell_minutes(arrival, departure)))
        if status in ('ORIGIN_UNVERIFIED', 'DESTINATION_UNVERIFIED', 'POTENTIAL_STOP_UNVERIFIED'):
            eligible.append(i)
    return result, eligible


def compile_passenger_graph(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_file():
        raise ValueError('Recovered railway database missing')
    if output == source or output.exists() or not output.parent.is_dir():
        raise FileExistsError('Output must be a new file in an existing directory')
    temporary = output.with_name(output.name + '.tmp')
    if temporary.exists():
        raise FileExistsError('Incomplete passenger graph already exists')
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src:
        src.execute('PRAGMA query_only=ON')
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'stations', 'trains', 'train_stops'} <= tables:
            raise ValueError('Invalid source railway schema')
        out = sqlite3.connect(temporary)
        try:
            out.executescript('''
                CREATE TABLE nodes(id TEXT PRIMARY KEY, mode TEXT NOT NULL);
                CREATE TABLE edges(origin TEXT NOT NULL, destination TEXT NOT NULL,
                    service_id TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
                    PRIMARY KEY(origin,destination,service_id,mode));
                CREATE INDEX ix_edges_origin ON edges(mode,origin);
                CREATE TABLE stop_classifications(train_number TEXT NOT NULL,
                    sequence INTEGER NOT NULL, station_code TEXT NOT NULL,
                    classification TEXT NOT NULL, dwell_minutes INTEGER,
                    PRIMARY KEY(train_number,sequence));
                CREATE INDEX ix_class_station ON stop_classifications(station_code,classification);
            ''')
            nodes = 0
            for (code,) in src.execute('SELECT code FROM stations'):
                if isinstance(code, str) and code:
                    nodes += out.execute('INSERT OR IGNORE INTO nodes VALUES (?,?)',
                                         ('rail:' + code, 'TRAIN')).rowcount
            if not nodes:
                raise ValueError('No railway nodes')
            cursor = src.execute('''
                SELECT s.train_number, s.sequence, s.station_code, s.arrival, s.departure
                FROM train_stops s JOIN trains t ON t.number=s.train_number
                ORDER BY s.train_number,s.sequence
            ''')
            stats = {'services_seen': 0, 'services_with_candidates': 0,
                     'potential_stops': 0, 'ambiguous_or_pass_through': 0,
                     'directed_edges': 0, 'invalid_services': 0}
            for train_number, group in groupby(cursor, key=lambda r: r[0]):
                stats['services_seen'] += 1
                records = [(r[1], r[2], r[3], r[4]) for r in group]
                classified, eligible = classify_service(records)
                if not classified:
                    stats['invalid_services'] += 1
                    continue
                for seq, code, classification, dwell in classified:
                    out.execute('INSERT INTO stop_classifications VALUES (?,?,?,?,?)',
                                (train_number, seq, code, classification, dwell))
                    if classification == 'POTENTIAL_STOP_UNVERIFIED':
                        stats['potential_stops'] += 1
                    elif classification in ('PASS_THROUGH_OR_AMBIGUOUS', 'AMBIGUOUS'):
                        stats['ambiguous_or_pass_through'] += 1
                # A service must have a valid origin and destination to create edges.
                if 0 not in eligible or len(records)-1 not in eligible:
                    stats['invalid_services'] += 1
                    continue
                stats['services_with_candidates'] += 1
                for a, b in zip(eligible, eligible[1:]):
                    origin, destination = 'rail:' + records[a][1], 'rail:' + records[b][1]
                    if origin == destination:
                        continue
                    stats['directed_edges'] += out.execute(
                        'INSERT OR IGNORE INTO edges VALUES (?,?,?,?,?)',
                        (origin, destination, train_number, 'TRAIN', 'STATIC_UNVERIFIED')).rowcount
            if not stats['directed_edges']:
                raise ValueError('No passenger-stop research edges')
            out.commit()
            if out.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Graph integrity check failed')
            out.close()
            os.link(temporary, output)
            temporary.unlink()
            return {'output': str(output), 'nodes': nodes, **stats,
                    'status': 'STATIC_UNVERIFIED', 'boarding_verified': False,
                    'live_verified': False}
        except Exception:
            out.close()
            temporary.unlink(missing_ok=True)
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', default='data/external/railway_community/rail_research_recovered.sqlite')
    parser.add_argument('--output', default='data/external/railway_community/rail_passenger_graph.sqlite')
    args = parser.parse_args()
    print(json.dumps(compile_passenger_graph(args.source, args.output), indent=2))


if __name__ == '__main__':
    main()
