'''Read-only service-continuous traversal of STATIC_UNVERIFIED rail passenger graph.

Candidate research only: does not prove train operation, boarding rights, fare,
availability or date-specific transfer feasibility.
'''
import argparse
import json
import sqlite3
from pathlib import Path

ALLOWED = frozenset({'ORIGIN_UNVERIFIED', 'DESTINATION_UNVERIFIED', 'POTENTIAL_STOP_UNVERIFIED'})
BOARD = frozenset({'ORIGIN_UNVERIFIED', 'POTENTIAL_STOP_UNVERIFIED'})
ALIGHT = frozenset({'DESTINATION_UNVERIFIED', 'POTENTIAL_STOP_UNVERIFIED'})


def find_direct_services(graph_path, origin, destination, *, limit=20, max_stops=400):
    # Return same-train candidates with a fully linked, directed service path.
    if not isinstance(origin, str) or not isinstance(destination, str):
        raise ValueError('Station codes must be strings')
    origin, destination = origin.strip().upper(), destination.strip().upper()
    if not origin.isalnum() or not destination.isalnum() or origin == destination:
        raise ValueError('Provide two different alphanumeric station codes')
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('limit must be 1..100')
    if type(max_stops) is not int or not 2 <= max_stops <= 1000:
        raise ValueError('max_stops must be 2..1000')
    path = Path(graph_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'stop_classifications', 'edges'} <= tables:
            raise ValueError('Passenger graph schema missing')
        # Indexes may not exist in older graphs; this remains read-only.
        services = db.execute('''
            SELECT DISTINCT a.train_number
            FROM stop_classifications a
            JOIN stop_classifications b ON b.train_number=a.train_number
            WHERE a.station_code=? AND b.station_code=? AND a.sequence < b.sequence
              AND a.classification IN ('ORIGIN_UNVERIFIED','POTENTIAL_STOP_UNVERIFIED')
              AND b.classification IN ('DESTINATION_UNVERIFIED','POTENTIAL_STOP_UNVERIFIED')
            ORDER BY a.train_number
        ''', (origin, destination)).fetchall()
        results = []
        for (service,) in services:
            stops = db.execute('''
                SELECT sequence,station_code,classification FROM stop_classifications
                WHERE train_number=? ORDER BY sequence
            ''', (service,)).fetchall()
            if not stops or len(stops) > max_stops:
                continue
            eligible = [(seq,code,cls) for seq,code,cls in stops if cls in ALLOWED]
            if len(eligible) < 2:
                continue
            # All candidate edges for this service must be from the passenger graph.
            edges = {(a,b) for a,b in db.execute('''
                SELECT origin,destination FROM edges
                WHERE service_id=? AND mode='TRAIN' AND status='STATIC_UNVERIFIED'
            ''', (service,))}
            for i, (seq,code,cls) in enumerate(eligible):
                if code != origin or cls not in BOARD:
                    continue
                for j in range(i+1, len(eligible)):
                    end_seq,end_code,end_cls = eligible[j]
                    if end_code != destination or end_cls not in ALIGHT:
                        continue
                    segment = eligible[i:j+1]
                    if all(('rail:'+a[1], 'rail:'+b[1]) in edges
                           for a,b in zip(segment,segment[1:])):
                        results.append({
                            'train_number': service,
                            'origin': origin, 'destination': destination,
                            'boarding_sequence': seq, 'alighting_sequence': end_seq,
                            'intermediate_potential_stops': max(0,len(segment)-2),
                            'traversed_edges': len(segment)-1,
                            'status': 'STATIC_UNVERIFIED',
                            'boarding_verified': False, 'live_verified': False,
                        })
                        break
                if results and results[-1]['train_number'] == service:
                    break
            if len(results) >= limit:
                break
        return results


def main():
    parser = argparse.ArgumentParser(description='Read-only research rail service traversal')
    parser.add_argument('origin', nargs='?')
    parser.add_argument('destination', nargs='?')
    parser.add_argument('--graph', default='data/external/railway_community/rail_passenger_graph.sqlite')
    parser.add_argument('--limit', type=int, default=20)
    args = parser.parse_args()
    pairs = [(args.origin,args.destination)] if args.origin and args.destination else [
        ('SBC','LTT'),('YPR','LTT'),('SC','NDLS'),('ADI','NDLS'),('BCT','NDLS'),('SBC','NDLS')]
    if bool(args.origin) != bool(args.destination):
        parser.error('Provide both origin and destination, or neither')
    for origin,destination in pairs:
        print(json.dumps({'route': origin+' -> '+destination,
                          'candidates': find_direct_services(args.graph,origin,destination,limit=args.limit)},indent=2))


if __name__ == '__main__':
    main()
