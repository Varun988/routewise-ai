"""Compile validated railway research stops into a separate directed service graph.

Every edge is STATIC_UNVERIFIED, never live inventory or a fare estimate.
"""
import argparse
import json
import os
import sqlite3
from pathlib import Path


def compile_rail_graph(source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not source.is_file():
        raise ValueError('Recovered railway research DB missing')
    if source == output or output.exists():
        raise FileExistsError('Output must be new and separate')
    if not output.parent.is_dir():
        raise ValueError('Output directory missing')
    temporary = output.with_name(output.name + '.tmp')
    if temporary.exists():
        raise FileExistsError('Incomplete graph compilation exists; inspect first')
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src:
        src.execute('PRAGMA query_only=ON')
        tables = {x[0] for x in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'stations','trains','train_stops'} <= tables:
            raise ValueError('Unexpected railway research schema')
        out = sqlite3.connect(temporary)
        try:
            out.executescript("""CREATE TABLE nodes(id TEXT PRIMARY KEY, mode TEXT NOT NULL);
                CREATE TABLE edges(origin TEXT NOT NULL, destination TEXT NOT NULL,
                    service_id TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
                    PRIMARY KEY(origin,destination,service_id,mode));
                CREATE INDEX idx_rail_edge_origin ON edges(mode,origin);""")
            nodes = 0
            for (code,) in src.execute('SELECT code FROM stations'):
                if not isinstance(code,str) or not code.strip():
                    continue
                nodes += out.execute('INSERT OR IGNORE INTO nodes VALUES (?,?)',('rail:'+code,'TRAIN')).rowcount
            if not nodes:
                raise ValueError('No railway nodes')
            edges = services = rejected = 0
            cursor = src.execute("""SELECT t.number, s.sequence, s.station_code
                FROM trains t JOIN train_stops s ON s.train_number=t.number
                ORDER BY t.number,s.sequence""")
            previous_number = None
            previous_code = None
            previous_sequence = None
            for number, sequence, code in cursor:
                if number != previous_number:
                    previous_number, previous_code, previous_sequence = number, None, None
                    services += 1
                if not isinstance(code,str) or not isinstance(sequence,int):
                    rejected += 1
                    previous_code = None
                    continue
                if previous_code is not None and sequence > previous_sequence and code != previous_code:
                    a, b = 'rail:'+previous_code, 'rail:'+code
                    if (out.execute('SELECT 1 FROM nodes WHERE id=?',(a,)).fetchone() and
                        out.execute('SELECT 1 FROM nodes WHERE id=?',(b,)).fetchone()):
                        edges += out.execute('INSERT OR IGNORE INTO edges VALUES (?,?,?,?,?)',
                            (a,b,number,'TRAIN','STATIC_UNVERIFIED')).rowcount
                    else:
                        rejected += 1
                previous_code, previous_sequence = code, sequence
            if not edges:
                raise ValueError('No valid railway graph edges')
            out.commit()
            integrity = out.execute('PRAGMA integrity_check').fetchone()[0]
            if integrity != 'ok':
                raise ValueError('Research graph integrity failure')
            out.close()
            os.link(temporary,output)
            temporary.unlink()
            return {'output':str(output),'nodes':nodes,'directed_edges':edges,
                    'services_seen':services,'skipped_edges':rejected,
                    'status':'STATIC_UNVERIFIED','live_verified':False}
        except Exception:
            out.close()
            temporary.unlink(missing_ok=True)
            raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',default='data/external/railway_community/rail_research_recovered.sqlite')
    p.add_argument('--output',default='data/external/railway_community/rail_research_graph.sqlite')
    a=p.parse_args()
    print(json.dumps(compile_rail_graph(a.source,a.output),indent=2))

if __name__=='__main__':
    main()
