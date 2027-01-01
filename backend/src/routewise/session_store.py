"""SQLite-backed intent sessions. Session IDs are bearer secrets, not authentication."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4

class SessionConflict(RuntimeError):
    pass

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
            # ROUTEWISE_AGENT_C5_2: migrate existing SQLite sessions in place.
            cols={row[1] for row in db.execute('PRAGMA table_info(agent_sessions)')}
            if 'revision' not in cols:
                db.execute('ALTER TABLE agent_sessions ADD COLUMN revision INTEGER NOT NULL DEFAULT 1')
            db.execute('CREATE INDEX IF NOT EXISTS agent_sessions_expiry ON agent_sessions(expires_at)')
            db.execute('CREATE TABLE IF NOT EXISTS agent_search_evidence ('
                       'session_id TEXT PRIMARY KEY, intent_hash TEXT NOT NULL, '
                       'evidence_json TEXT NOT NULL, created_at TEXT NOT NULL, '
                       'expires_at TEXT NOT NULL, '
                       'FOREIGN KEY(session_id) REFERENCES agent_sessions(session_id))')
            db.execute('CREATE INDEX IF NOT EXISTS agent_evidence_expiry ON agent_search_evidence(expires_at)')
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

    # ROUTEWISE_AGENT_C5_2: read intent and revision from one SQLite snapshot.
    def read_with_revision(self,key):
        if not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{32}',key):return {},None
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            row=db.execute('SELECT intent_json,revision FROM agent_sessions '
                           'WHERE session_id=? AND expires_at>?',(key,self._now().isoformat())).fetchone()
        return (json.loads(row[0]),row[1]) if row else ({},None)

    def save(self,key,fields,*,expected_revision=None):
        if not isinstance(fields,dict):raise ValueError('Intent must be a dictionary')
        data=json.dumps(fields,separators=(',',':'),sort_keys=True,allow_nan=False)
        if len(data.encode('utf-8'))>16384:raise ValueError('Session intent exceeds size limit')
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision<1):
            raise ValueError('Invalid session revision')
        if key is not None and not self.exists(key):raise ValueError('Unknown or expired session')
        key=key or uuid4().hex
        now=self._now()
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('BEGIN IMMEDIATE')
            expires=(now+timedelta(seconds=self.ttl_seconds)).isoformat()
            if expected_revision is None:
                # Preserve legacy direct-store callers, but still increment revision.
                db.execute('INSERT INTO agent_sessions(session_id,intent_json,expires_at,updated_at,revision) '
                           'VALUES(?,?,?,?,1) ON CONFLICT(session_id) DO UPDATE SET '
                           'intent_json=excluded.intent_json,expires_at=excluded.expires_at,'
                           'updated_at=excluded.updated_at,revision=agent_sessions.revision+1',
                           (key,data,expires,now.isoformat()))
            else:
                cur=db.execute('UPDATE agent_sessions SET intent_json=?,expires_at=?,updated_at=?,revision=revision+1 '
                               'WHERE session_id=? AND revision=? AND expires_at>?',
                               (data,expires,now.isoformat(),key,expected_revision,now.isoformat()))
                if cur.rowcount!=1:
                    db.rollback()
                    raise SessionConflict('Session was updated by another request')
            db.commit()
        return key

    def save_evidence(self, key, intent, result, *, ttl_seconds=1800, max_bytes=65536):
        """Persist a sanitized latest-search snapshot for an existing session."""
        if type(ttl_seconds) is not int or not 60 <= ttl_seconds <= 3600:
            raise ValueError('Invalid evidence TTL')
        if type(max_bytes) is not int or not 1024 <= max_bytes <= 262144:
            raise ValueError('Invalid evidence maximum size')
        if not self.exists(key):
            raise ValueError('Unknown or expired session')
        identity=_evidence_intent_hash(intent)
        data=json.dumps(_evidence_snapshot(result),sort_keys=True,separators=(',',':'),allow_nan=False)
        if len(data.encode('utf-8'))>max_bytes:
            raise ValueError('Evidence exceeds configured size limit')
        now=self._now()
        expiry=(now+timedelta(seconds=ttl_seconds)).isoformat()
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('BEGIN IMMEDIATE')
            # Recheck within transaction to avoid storing against expired sessions.
            valid=db.execute('SELECT 1 FROM agent_sessions WHERE session_id=? AND expires_at>?',
                             (key,now.isoformat())).fetchone()
            if not valid:
                raise ValueError('Unknown or expired session')
            # ROUTEWISE_AGENT_C5_2: a delayed search must not write evidence
            # after another request has changed the session intent.
            current=db.execute('SELECT intent_json FROM agent_sessions WHERE session_id=?',(key,)).fetchone()
            if current is None or _evidence_intent_hash(json.loads(current[0]))!=identity:
                db.rollback()
                raise SessionConflict('Search intent no longer matches session')
            db.execute('INSERT INTO agent_search_evidence '
                       '(session_id,intent_hash,evidence_json,created_at,expires_at) '
                       'VALUES(?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET '
                       'intent_hash=excluded.intent_hash,evidence_json=excluded.evidence_json,'
                       'created_at=excluded.created_at,expires_at=excluded.expires_at',
                       (key,identity,data,now.isoformat(),expiry))
            db.commit()

    def read_evidence(self, key, intent):
        """Return evidence only for an unexpired session and matching search intent."""
        if not self.exists(key):return None
        identity=_evidence_intent_hash(intent)
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            row=db.execute('SELECT evidence_json FROM agent_search_evidence '
                           'WHERE session_id=? AND intent_hash=? AND expires_at>?',
                           (key,identity,self._now().isoformat())).fetchone()
        return json.loads(row[0]) if row else None

    def cleanup(self):
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('DELETE FROM agent_search_evidence WHERE expires_at<=? OR session_id IN '
                       '(SELECT session_id FROM agent_sessions WHERE expires_at<=?)',
                       (self._now().isoformat(),self._now().isoformat()))
            cur=db.execute('DELETE FROM agent_sessions WHERE expires_at<=?',(self._now().isoformat(),))
            db.commit()
            return cur.rowcount


# ROUTEWISE_EVIDENCE_B1
def _evidence_intent_hash(intent):
    import hashlib
    if not isinstance(intent, dict):
        raise ValueError('Evidence intent must be a dictionary')
    encoded=json.dumps(intent,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()

def _evidence_safe_str(value, limit=120):
    return value if isinstance(value,str) and 0 < len(value) <= limit and all(ord(c) >= 32 for c in value) else None

def _evidence_snapshot(result):
    """Allowlist V2 facts; never store full/raw provider payloads."""
    if not isinstance(result,dict):
        raise ValueError('Evidence result must be an object')
    output={'routes':[], 'conditional_route_count':0, 'rail_discovery':[],
            'warnings':[], 'search_coverage':{}, 'provider_coverage':{}}
    for route in (result.get('routes') if isinstance(result.get('routes'),list) else [])[:10]:
        if not isinstance(route,dict):continue
        row={}
        for key in ('total_fare_paise','duration_minutes','transfers'):
            value=route.get(key)
            if type(value) is int and value >= 0:row[key]=value
        legs=[]
        for leg in (route.get('legs') if isinstance(route.get('legs'),list) else [])[:4]:
            if not isinstance(leg,dict):continue
            entry={}
            for key in ('mode','provider','service_id','origin_stop','destination_stop',
                        'departure','arrival','availability','data_mode','observed_at'):
                value=_evidence_safe_str(leg.get(key))
                if value is not None:entry[key]=value
            if type(leg.get('fare_paise')) is int and leg['fare_paise']>=0:
                entry['fare_paise']=leg['fare_paise']
            legs.append(entry)
        row['legs']=legs
        output['routes'].append(row)
    conditional=result.get('conditional_routes')
    if isinstance(conditional,list):output['conditional_route_count']=len(conditional)
    for record in (result.get('rail_discovery') if isinstance(result.get('rail_discovery'),list) else [])[:30]:
        if not isinstance(record,dict) or record.get('kind')!='TRAIN':continue
        number=_evidence_safe_str(record.get('train_number'),5)
        if number is None or not (len(number)==5 and number.isascii() and number.isdigit()):continue
        row={'kind':'TRAIN','train_number':number}
        for key in ('availability_category','availability_status','availability_exclusion','rejection_reason'):
            value=_evidence_safe_str(record.get(key),80)
            if value is not None:row[key]=value
        for key in ('availability_cached','availability_eligible'):
            if type(record.get(key)) is bool:row[key]=record[key]
        output['rail_discovery'].append(row)
    warnings=result.get('warnings')
    if isinstance(warnings,list):
        output['warnings']=[x for x in warnings[:30] if _evidence_safe_str(x,80) is not None]
    coverage=result.get('search_coverage')
    if isinstance(coverage,dict):
        for key in ('planned_queries','attempted_queries','skipped_queries','failed_queries',
                    'inventory_previews','cached_provider_queries'):
            if type(coverage.get(key)) is int and coverage[key]>=0:
                output['search_coverage'][key]=coverage[key]
    provider=result.get('provider_coverage')
    if isinstance(provider,dict) and isinstance(provider.get('outcome_counts'),dict):
        counts={}
        for key in ('OK','FAILED','NO_ELIGIBLE_INVENTORY','SKIPPED'):
            val=provider['outcome_counts'].get(key)
            if type(val) is int and val>=0:counts[key]=val
        output['provider_coverage']['outcome_counts']=counts
    return output
