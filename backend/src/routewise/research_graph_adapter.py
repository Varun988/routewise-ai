"""Service-aware, read-only static topology discovery.

Results are NOT fares, schedules for a date, or verified bookable inventory.
Exact namespaced stop IDs are required; no substring city matching.
"""
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class ResearchCandidate:
    mode: str
    origin_stop: str
    destination_stop: str
    service_ids: tuple[str, ...]
    interchange_stops: tuple[str, ...]
    hops: int
    status: str = 'STATIC_UNVERIFIED'
    bookable: bool = False

    @property
    def service_id(self):
        return self.service_ids[0] if len(self.service_ids) == 1 else None


class ResearchGraph:
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_file():
            raise ValueError('Research graph database missing')

    def find(self, origin_stop, destination_stop, *, max_hops=120,
             max_expansions=200000, max_results=10, max_changes=1):
        for name, value, limit in (
            ('max_hops', max_hops, 300),
            ('max_expansions', max_expansions, 500000),
            ('max_results', max_results, 20),
            ('max_changes', max_changes, 1),
        ):
            if type(value) is not int or not 0 <= value <= limit or (name != 'max_changes' and value == 0):
                raise ValueError('Invalid ' + name)
        for stop in (origin_stop, destination_stop):
            if not isinstance(stop, str) or len(stop) > 150 or not stop.startswith(('rail:', 'bus:')):
                raise ValueError('Reviewed namespaced stop ID required')
        if origin_stop == destination_stop:
            return ()
        with sqlite3.connect(self.path.resolve().as_uri() + '?mode=ro', uri=True, timeout=5) as db:
            db.execute('PRAGMA query_only=ON')
            endpoint_modes = dict(db.execute('SELECT id,mode FROM nodes WHERE id IN (?,?)',
                                             (origin_stop, destination_stop)))
            if len(endpoint_modes) != 2:
                raise ValueError('Unknown endpoint')
            mode = endpoint_modes[origin_stop]
            if mode != endpoint_modes[destination_stop] or mode not in ('TRAIN', 'BUS'):
                return ()
            # Build a service-specific directed adjacency once from a streaming scan.
            # Train numbers are not globally unique to direction; bus trip IDs can
            # collide across feeds. Stop namespace is part of the service key.
            adjacency = defaultdict(list)
            cursor = db.execute("SELECT origin,destination,service_id FROM edges WHERE mode=? AND status='STATIC_UNVERIFIED'", (mode,))
            for src, dst, service in cursor:
                if not isinstance(service, str) or not service:
                    continue
                if mode == 'BUS':
                    src_ns = ':'.join(src.split(':')[:2])
                    dst_ns = ':'.join(dst.split(':')[:2])
                    if src_ns != dst_ns:
                        continue
                    key = src_ns + ':' + service
                else:
                    key = service
                adjacency[src].append((dst, key))
            # BFS counts transport service changes, not stations as legs.
            # No changes of mode or unverified local transfers are allowed.
            queue = deque([(origin_stop, None, (origin_stop,), (), ())])
            found = []
            expanded = 0
            seen = set()
            while queue and expanded < max_expansions and len(found) < max_results:
                stop, current_service, visited, services, changes = queue.popleft()
                expanded += 1
                if stop == destination_stop and services:
                    found.append(ResearchCandidate(mode, origin_stop, destination_stop,
                                                   services, changes, len(visited)-1))
                    continue
                if len(visited)-1 >= max_hops:
                    continue
                for nxt, sid in adjacency.get(stop, ()):
                    if nxt in visited:
                        continue
                    if current_service is None:
                        new_services, new_changes = (sid,), ()
                    elif sid == current_service:
                        new_services, new_changes = services, changes
                    elif len(changes) < max_changes:
                        new_services, new_changes = services + (sid,), changes + (stop,)
                    else:
                        continue
                    # Do not merge different routes that merely share a stop;
                    # visited nodes protect against cycles in static feeds.
                    state = (nxt, sid, len(new_changes), len(visited))
                    if state in seen:
                        continue
                    seen.add(state)
                    if len(queue) >= max_expansions:
                        break
                    queue.append((nxt, sid, visited + (nxt,), new_services, new_changes))
            return tuple(found)
