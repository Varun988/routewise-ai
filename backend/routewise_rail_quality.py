'''Read-only railway data quality audit. Static research, not live service evidence.'''
import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path

BOARD = {'ORIGIN_UNVERIFIED', 'POTENTIAL_STOP_UNVERIFIED'}
ALIGHT = {'DESTINATION_UNVERIFIED', 'POTENTIAL_STOP_UNVERIFIED'}
ELIGIBLE = BOARD | ALIGHT


def audit_route(recovered, graph, train, origin, destination):
    with sqlite3.connect(Path(recovered).resolve().as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(Path(graph).resolve().as_uri() + '?mode=ro', uri=True) as db:
        src.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA query_only=ON')
        source = src.execute('SELECT sequence,station_code,arrival,departure FROM train_stops WHERE train_number=? ORDER BY sequence', (train,)).fetchall()
        classifications = db.execute('SELECT sequence,station_code,classification FROM stop_classifications WHERE train_number=? ORDER BY sequence', (train,)).fetchall()
        result = {'train_number':train, 'route':origin+' -> '+destination, 'source_stops':len(source),
                  'classified_stops':len(classifications), 'status':'STATIC_UNVERIFIED'}
        starts = [x for x in source if x[1] == origin]
        ends = [x for x in source if x[1] == destination]
        ordered = any(a[0] < b[0] for a in starts for b in ends)
        result['ordered_in_source'] = ordered
        if not ordered:
            result['diagnosis'] = 'NO_ORDERED_SOURCE_PAIR'
            return result
        if not classifications:
            result['diagnosis'] = 'NO_CLASSIFICATIONS_FOR_SERVICE'
            return result
        board = [x for x in classifications if x[1] == origin and x[2] in BOARD]
        alight = [x for x in classifications if x[1] == destination and x[2] in ALIGHT]
        result['origin_classifications'] = sorted({x[2] for x in classifications if x[1] == origin})
        result['destination_classifications'] = sorted({x[2] for x in classifications if x[1] == destination})
        if not board or not alight:
            result['diagnosis'] = 'BOARDING_OR_ALIGHTING_CLASSIFICATION_REJECTED'
            return result
        edges = {(a,b) for a,b in db.execute("SELECT origin,destination FROM edges WHERE service_id=? AND mode='TRAIN' AND status='STATIC_UNVERIFIED'", (train,))}
        for a in board:
            for b in alight:
                if a[0] >= b[0]:
                    continue
                segment = [x for x in classifications if a[0] <= x[0] <= b[0] and x[2] in ELIGIBLE]
                if segment and segment[0] == a and segment[-1] == b:
                    missing = [(u[1],v[1]) for u,v in zip(segment,segment[1:]) if ('rail:'+u[1], 'rail:'+v[1]) not in edges]
                    result['missing_edges'] = missing[:10]
                    result['candidate_stops'] = len(segment)
                    result['diagnosis'] = 'INCOMPLETE_GRAPH_PATH' if missing else 'PATH_PRESENT'
                    return result
        result['diagnosis'] = 'NO_ORDERED_ELIGIBLE_PAIR'
        return result


def audit_services(recovered, graph):
    with sqlite3.connect(Path(recovered).resolve().as_uri()+'?mode=ro',uri=True) as src, sqlite3.connect(Path(graph).resolve().as_uri()+'?mode=ro',uri=True) as db:
        src.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA query_only=ON')
        trains = [x[0] for x in src.execute('SELECT number FROM trains')] if 'number' in {x[1] for x in src.execute('PRAGMA table_info(trains)')} else []
        if not trains:
            trains = [x[0] for x in src.execute('SELECT DISTINCT train_number FROM train_stops')]
        classified = {x[0] for x in db.execute('SELECT DISTINCT train_number FROM stop_classifications')}
        edged = {x[0] for x in db.execute('SELECT DISTINCT service_id FROM edges')}
        counts = Counter()
        samples = {}
        for train in trains:
            if train not in classified:
                reason = 'NO_CLASSIFICATIONS'
            elif train not in edged:
                reason = 'CLASSIFIED_WITHOUT_PASSENGER_EDGES'
            else:
                reason = 'HAS_PASSENGER_EDGES'
            counts[reason] += 1
            if reason != 'HAS_PASSENGER_EDGES':
                samples.setdefault(reason, [])
                if len(samples[reason]) < 10:
                    samples[reason].append(train)
        return {'services_examined':len(trains),'categories':dict(counts),'samples':samples,
                'note':'Classification and graph coverage only; not proof of service validity'}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--recovered',default='data/external/railway_community/rail_research_recovered.sqlite')
    p.add_argument('--graph',default='data/external/railway_community/rail_passenger_graph.sqlite')
    args=p.parse_args()
    checks=[('16530','SBC','LTT'),('11018','YPR','LTT'),('11014','SBC','LTT'),('12723','SC','NDLS')]
    print(json.dumps({'route_diagnostics':[audit_route(args.recovered,args.graph,*c) for c in checks],
                      'service_coverage':audit_services(args.recovered,args.graph)},indent=2))

if __name__=='__main__':
    main()
