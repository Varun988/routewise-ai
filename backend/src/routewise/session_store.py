"""SQLite-backed intent sessions. Session IDs are bearer secrets, not authentication."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

class SQLiteSessions:
    def __init__(self, path, *, ttl_seconds=604800, clock=None):
        if not isinstance(ttl_seconds,int) or not 60 <= ttl_seconds <= 2592000:
            raise ValueError('Invalid session TTL')
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.ttl_seconds=ttl_seconds
        self.clock=clock or (lambda: datetime.now(timezone.utc))
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS agent_sessions ('
                       'session_id TEXT PRIMARY KEY, intent_json TEXT NOT NULL, '
                       'expires_at TEXT NOT NULL, updated_at TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS agent_sessions_expiry ON agent_sessions(expires_at)')
            db.commit()

    def _now(self):
        now=self.clock()
        if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError('Clock must be timezone-aware')
        return now.astimezone(timezone.utc)

    def exists(self, key):
        if not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{32}',key):
            return False
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            row=db.execute('SELECT 1 FROM agent_sessions WHERE session_id=? AND expires_at>?',
                           (key,self._now().isoformat())).fetchone()
        return row is not None

    def read(self,key):
        if not self.exists(key):return {}
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            row=db.execute('SELECT intent_json FROM agent_sessions WHERE session_id=?', (key,)).fetchone()
        return json.loads(row[0]) if row else {}

    def save(self,key,fields):
        if not isinstance(fields,dict):raise ValueError('Intent must be a dictionary')
        data=json.dumps(fields,separators=(',',':'),sort_keys=True,allow_nan=False)
        if len(data.encode('utf-8'))>16384:raise ValueError('Session intent exceeds size limit')
        if key is not None and not self.exists(key):raise ValueError('Unknown or expired session')
        key=key or uuid4().hex
        now=self._now()
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO agent_sessions(session_id,intent_json,expires_at,updated_at) '
                       'VALUES(?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET '
                       'intent_json=excluded.intent_json,expires_at=excluded.expires_at,updated_at=excluded.updated_at',
                       (key,data,(now+timedelta(seconds=self.ttl_seconds)).isoformat(),now.isoformat()))
            db.commit()
        return key

    def cleanup(self):
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            cur=db.execute('DELETE FROM agent_sessions WHERE expires_at<=?',(self._now().isoformat(),))
            db.commit()
            return cur.rowcount
