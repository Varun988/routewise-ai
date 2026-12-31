"""Safe network integration boundaries for RouteWise.

The SQLite graph is untrusted offline inventory until provenance is established.
Only operator-reviewed manifests may be used for v2 topology discovery.
"""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sqlite3


class GraphAuditError(ValueError):
    pass


@dataclass(frozen=True)
class GraphAudit:
    snapshot_date: str | None
    terminals: int
    services: int
    transfers: int
    unknown_modes: tuple[str, ...]
    invalid_services: tuple[str, ...]
    waitlisted: int
    note: str = 'OFFLINE_ONLY: source, fare units, timezone and freshness unverified'


def audit_sqlite_graph(path='data/routewise_graph.sqlite', *, max_rows=10000):
    """Read-only audit. Never exposes SQLite services as bookable inventory."""
    if type(max_rows) is not int or not 1 <= max_rows <= 10000:
        raise GraphAuditError('Invalid row limit')
    file = Path(path)
    if not file.is_file() or file.stat().st_size > 20_000_000:
        raise GraphAuditError('Missing or oversized graph database')
    db = None
    try:
        db = sqlite3.connect(file.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
        db.execute('PRAGMA query_only=ON')
        expected = {
            'metadata': {'key', 'value'},
            'terminals': {'code', 'city', 'kind'},
            'services': {'id', 'mode', 'origin', 'destination', 'departure', 'arrival', 'fare', 'status'},
            'transfers': {'origin', 'destination', 'minutes', 'fare'},
        }
        for name, columns in expected.items():
            actual = {r[1] for r in db.execute('PRAGMA table_info(' + name + ')')}
            if not columns <= actual:
                raise GraphAuditError('Unexpected graph schema: ' + name)
        counts = {}
        for name in ('terminals', 'services', 'transfers'):
            count = db.execute('SELECT count(*) FROM ' + name).fetchone()[0]
            if count > max_rows:
                raise GraphAuditError('Graph exceeds row limit')
            counts[name] = count
        metadata = dict(db.execute('SELECT key, value FROM metadata LIMIT ?', (max_rows,)))
        terminals = {row[0] for row in db.execute('SELECT code FROM terminals LIMIT ?', (max_rows,))}
        unknown, invalid, waitlisted = set(), [], 0
        for sid, mode, origin, destination, dep, arr, fare, status in db.execute(
            'SELECT id, mode, origin, destination, departure, arrival, fare, status FROM services LIMIT ?', (max_rows,)
        ):
            if not isinstance(mode, str) or mode.lower() not in ('train', 'bus', 'flight'):
                unknown.add(str(mode))
            if isinstance(status, str) and status.strip().upper() in ('WL', 'WAITLIST'):
                waitlisted += 1
            try:
                d, a = datetime.fromisoformat(dep), datetime.fromisoformat(arr)
                valid = (origin in terminals and destination in terminals and d < a
                         and type(fare) in (int, float) and fare >= 0
                         and isinstance(status, str) and bool(status.strip()))
            except (ValueError, TypeError):
                valid = False
            if not valid:
                invalid.append(str(sid))
        return GraphAudit(metadata.get('snapshot_date'), counts['terminals'],
                          counts['services'], counts['transfers'],
                          tuple(sorted(unknown)), tuple(invalid), waitlisted)
    except sqlite3.DatabaseError as exc:
        raise GraphAuditError('Unreadable graph database') from exc
    finally:
        if db is not None:
            db.close()


def reviewed_v2_config(manifest_path, guard, **config_kwargs):
    """Connect reviewed topology to the existing guarded v2 coordinator.

    Caller supplies its already-configured ProviderGuard and adapters.
    This function never creates a permissive guard or calls a provider.
    """
    from .curated_network_manifest import load_curated_network
    from .api.v2 import V2Config
    from .provider_guard import ProviderGuard
    if not isinstance(guard, ProviderGuard):
        raise ValueError('Existing ProviderGuard required')
    edges, registry = load_curated_network(manifest_path)
    return V2Config(tuple(edges), registry, guard, **config_kwargs)
