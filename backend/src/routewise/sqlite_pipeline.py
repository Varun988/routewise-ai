"""Read-only SQLite-backed bounded search. Synthetic snapshots only."""
from .core.config import get_settings
import sqlite3
from contextlib import closing
from datetime import date,datetime
from pathlib import Path
from .graph_store import build_snapshot
from .terminal_planner import Service,Transfer,TERMINALS
from .scalable_search import TransportGraph,SearchLimits,search
DEFAULT_DB=Path(__file__).resolve().parents[2]/'data'/'routewise_graph.sqlite'

def database_path():
    value = get_settings().routewise_graph_db
    return Path(value) if value else DEFAULT_DB

def initialize(path=None,day=date(2027,1,5)):
    path=Path(path or database_path());path.parent.mkdir(parents=True,exist_ok=True)
    counts=build_snapshot(str(path),day)
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
            db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('snapshot_date',day.isoformat()))
            db.commit()
    return counts

def load_graph(path=None):
    path=Path(path or database_path())
    if not path.is_file():raise FileNotFoundError(f'No graph snapshot: {path}')
    with closing(sqlite3.connect(f'file:{path}?mode=ro',uri=True)) as db:
        saved=db.execute("SELECT value FROM metadata WHERE key='snapshot_date'").fetchone()
        if not saved:raise ValueError('Snapshot date metadata missing')
        rows=db.execute('SELECT id,mode,origin,destination,departure,arrival,fare,status FROM services').fetchall()
        local=db.execute('SELECT origin,destination,minutes,fare FROM transfers').fetchall()
        codes={row[0] for row in db.execute('SELECT code FROM terminals')}
    if not codes.issubset(TERMINALS):raise ValueError('Unknown terminals in snapshot')
    services=[Service(i,m,a,b,datetime.fromisoformat(dep),datetime.fromisoformat(arr),fare,status)
              for i,m,a,b,dep,arr,fare,status in rows]
    transfers=[Transfer(*r) for r in local]
    return date.fromisoformat(saved[0]),TransportGraph(services,transfers)

def run(day,origin='BLR',destination='DEL',max_expansions=2000,max_results=10,
        max_intercity_legs=3,max_duration_hours=72,allow_rac=False,path=None):
    snapshot_day,graph=load_graph(path)
    if day!=snapshot_day:raise ValueError(f'Snapshot is for {snapshot_day}, not {day}')
    result=search(graph,origin,destination,SearchLimits(max_expansions,max_intercity_legs,max_duration_hours,max_results),allow_rac)
    return {'data_mode':'SYNTHETIC','first_last_mile_included':False,
            'snapshot_date':snapshot_day.isoformat(),**result}

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('command',choices=['init','search']);p.add_argument('--date',default='2027-01-05')
    args=p.parse_args();day=date.fromisoformat(args.date)
    if args.command=='init':print('Synthetic snapshot created:',initialize(day=day))
    else:
        from pprint import pprint
        pprint(run(day))
