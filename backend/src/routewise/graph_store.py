"""Local SQLite snapshot of synthetic transportation graph; no live data."""
import sqlite3
from datetime import date
from .terminal_planner import TERMINALS,TRANSFERS,fixtures
SCHEMA="""CREATE TABLE IF NOT EXISTS terminals(code TEXT PRIMARY KEY, city TEXT, kind TEXT);
CREATE TABLE IF NOT EXISTS services(id TEXT PRIMARY KEY, mode TEXT, origin TEXT, destination TEXT, departure TEXT, arrival TEXT, fare INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS transfers(origin TEXT, destination TEXT, minutes INTEGER, fare INTEGER, PRIMARY KEY(origin,destination));"""
def build_snapshot(path:str,day:date)->dict:
    db=sqlite3.connect(path)
    try:
        db.executescript(SCHEMA)
        for table in ('terminals','services','transfers'):db.execute('DELETE FROM '+table)
        db.executemany('INSERT INTO terminals VALUES(?,?,?)',[(x.code,x.city,x.kind) for x in TERMINALS.values()])
        db.executemany('INSERT INTO services VALUES(?,?,?,?,?,?,?,?)',[(s.id,s.mode,s.start,s.end,s.depart.isoformat(),s.arrive.isoformat(),s.fare,s.status) for s in fixtures(day)])
        db.executemany('INSERT INTO transfers VALUES(?,?,?,?)',[(t.start,t.end,t.minutes,t.fare) for t in TRANSFERS])
        db.commit()
        return {table:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in ('terminals','services','transfers')}
    finally:db.close()
