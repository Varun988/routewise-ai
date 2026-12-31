"""Bounded, read-only nationwide static evidence. Never live inventory."""
from collections import deque
from pathlib import Path
import sqlite3
import time

def discover(database, origin, destination, max_hops=3, max_results=5):
    if not all(isinstance(x,str) and 1 <= len(x) <= 120 for x in (origin,destination)) or origin==destination:
        raise ValueError('Distinct explicit node IDs required')
    if not 1 <= max_hops <= 4 or not 1 <= max_results <= 10:
        raise ValueError('Invalid limits')
    path=Path(database)
    if not path.is_file():
        raise ValueError('Research database missing')
    deadline=time.monotonic()+4
    queue=deque([(origin,(),frozenset((origin,)))])
    paths=[]; expansions=0; truncated=False
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        db.set_progress_handler(lambda: int(time.monotonic()>deadline),20000)
        try:
            known={x[0] for x in db.execute('SELECT id FROM nodes WHERE id IN (?,?)',(origin,destination))}
            if len(known)!=2:
                raise ValueError('Unknown research node ID')
            while queue and len(paths)<max_results:
                if time.monotonic()>deadline or expansions>=300:
                    truncated=True;break
                node,legs,seen=queue.popleft()
                if len(legs)>=max_hops:continue
                expansions+=1
                rows=db.execute('SELECT mode,origin,destination,service_id,status FROM edges WHERE origin=? LIMIT 101',(node,)).fetchall()
                if len(rows)>100:truncated=True
                for mode,a,b,service,status in rows[:100]:
                    if b in seen or mode not in ('TRAIN','BUS'):continue
                    leg={'mode':mode,'origin':a,'destination':b,'service_id':service,'status':status}
                    candidate=(*legs,leg)
                    if b==destination:
                        paths.append(candidate)
                        if len(paths)>=max_results:break
                    elif len(candidate)<max_hops:
                        queue.append((b,candidate,seen|{b}))
        except sqlite3.OperationalError as exc:
            if 'interrupted' in str(exc).lower():truncated=True
            else:raise ValueError('Research query failed') from exc
        finally:db.set_progress_handler(None,0)
    return {'data_mode':'STATIC_UNVERIFIED_RESEARCH','live_verified':False,'fares_verified':False,
            'availability_verified':False,'transfers_verified':False,'origin_node':origin,
            'destination_node':destination,'expansions':expansions,'truncated':truncated or bool(queue),
            'paths':paths,'warnings':['NO_FLIGHT_EDGES','ADJACENT_STOP_EVIDENCE_ONLY']}
