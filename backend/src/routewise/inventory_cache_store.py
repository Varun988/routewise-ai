"""SQLite persistence for normalized, non-bookable inventory previews.

This store is NOT wired into provider execution. It never establishes current
availability or a verified/bookable itinerary. No raw provider payloads.
"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .multimodal import Mode
from .option_previews import OptionPreview
from .provider_query_planner import ProviderQuery


class InventoryCacheError(ValueError):
    pass


class SQLiteInventoryCache:
    def __init__(self, path, *, ttl_seconds=60, clock=None, max_items=200, namespace='default'):
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 3600:
            raise InventoryCacheError('Invalid TTL')
        if type(max_items) is not int or not 1 <= max_items <= 2000:
            raise InventoryCacheError('Invalid item limit')
        if clock is not None and not callable(clock):
            raise InventoryCacheError('Invalid clock')
        if not isinstance(namespace, str) or not 1 <= len(namespace) <= 128 or not all(
                c.isascii() and (c.isalnum() or c in '-_.') for c in namespace):
            raise InventoryCacheError('Invalid cache namespace')
        self.namespace = namespace
        self.path = Path(path)
        if not str(path).strip() or self.path.is_dir():
            raise InventoryCacheError('Invalid database path')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        with self._connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS inventory_cache ('
                       'cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL, '
                       'expires_at TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS inventory_cache_expiry '
                       'ON inventory_cache(expires_at)')
            db.execute('CREATE TABLE IF NOT EXISTS inventory_claims ('
                       'cache_key TEXT PRIMARY KEY, owner TEXT NOT NULL, '
                       'expires_at TEXT NOT NULL)')

    def _connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def _now(self):
        value = self.clock()
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise InventoryCacheError('Timezone-aware clock required')
        return value.astimezone(timezone.utc)

    def _key(self, provider, query):
        if not isinstance(provider, str) or not provider.strip() or not isinstance(query, ProviderQuery):
            raise InventoryCacheError('Provider and ProviderQuery required')
        if query.mode not in ('BUS', 'TRAIN', 'FLIGHT'):
            raise InventoryCacheError('Unsupported mode')
        if not all(isinstance(v, str) and v.strip() for v in (query.origin, query.destination)):
            raise InventoryCacheError('Invalid location')
        # tentative_date is planning metadata, not a provider request parameter.
        return json.dumps([self.namespace, provider.strip().casefold(), query.mode,
                           query.origin.strip().casefold(), query.destination.strip().casefold(),
                           query.journey_date.isoformat()], separators=(',', ':'))

    @staticmethod
    def _encode(item):
        return {'mode': item.mode.value, 'provider': item.provider,
                'service_id': item.service_id, 'origin_stop': item.origin_stop,
                'destination_stop': item.destination_stop,
                'departure': item.departure.isoformat(), 'arrival': item.arrival.isoformat(),
                'fare_paise': item.fare_paise, 'observed_at': item.observed_at.isoformat(),
                'availability_status': item.availability_status, 'data_mode': item.data_mode,
                'verified': False, 'booking_guaranteed': False}

    @staticmethod
    def _decode(data):
        if not isinstance(data, dict):
            raise InventoryCacheError('Invalid cached record')
        try:
            return OptionPreview(mode=Mode(data['mode']), provider=data['provider'],
                service_id=data['service_id'], origin_stop=data['origin_stop'],
                destination_stop=data['destination_stop'],
                departure=datetime.fromisoformat(data['departure']),
                arrival=datetime.fromisoformat(data['arrival']),
                fare_paise=data['fare_paise'], observed_at=datetime.fromisoformat(data['observed_at']),
                availability_status=data['availability_status'], data_mode=data['data_mode'],
                verified=data['verified'], booking_guaranteed=data['booking_guaranteed'])
        except (KeyError, TypeError, ValueError) as exc:
            raise InventoryCacheError('Invalid cached record') from exc

    def put(self, provider, query, previews, *, claim_owner=None):
        if claim_owner is not None:
            self._validate_claim(claim_owner)
        key = self._key(provider, query)
        if not isinstance(previews, (tuple, list)) or len(previews) > self.max_items:
            raise InventoryCacheError('Invalid inventory batch')
        now = self._now()
        items = tuple(previews)
        if any(not isinstance(p, OptionPreview) or p.mode.value != query.mode or
               p.observed_at.astimezone(timezone.utc) > now or
               p.observed_at.astimezone(timezone.utc) + timedelta(seconds=self.ttl_seconds) <= now
               for p in items):
            raise InventoryCacheError('Invalid or stale inventory')
        expiry = min([now + timedelta(seconds=self.ttl_seconds)] +
                     [p.observed_at.astimezone(timezone.utc) + timedelta(seconds=self.ttl_seconds)
                      for p in items])
        payload = json.dumps({'version': 1, 'items': [self._encode(p) for p in items]},
                             separators=(',', ':'), allow_nan=False)
        with self._connect() as db:
            if claim_owner is not None:
                db.execute('BEGIN IMMEDIATE')
                claim = db.execute('SELECT owner,expires_at FROM inventory_claims '
                                   'WHERE cache_key=?', (key,)).fetchone()
                if (claim is None or claim[0] != claim_owner or
                        datetime.fromisoformat(claim[1]).astimezone(timezone.utc) <= self._now()):
                    return False
            db.execute('INSERT INTO inventory_cache(cache_key,payload,expires_at) VALUES(?,?,?) '
                       'ON CONFLICT(cache_key) DO UPDATE SET payload=excluded.payload, '
                       'expires_at=excluded.expires_at', (key, payload, expiry.isoformat()))
            return True

    def get(self, provider, query):
        key = self._key(provider, query)
        now = self._now()
        with self._connect() as db:
            row = db.execute('SELECT payload,expires_at FROM inventory_cache WHERE cache_key=?',
                             (key,)).fetchone()
            if row is None:
                return None
            try:
                if datetime.fromisoformat(row[1]).astimezone(timezone.utc) <= now:
                    db.execute('DELETE FROM inventory_cache WHERE cache_key=?', (key,))
                    return None
                payload = json.loads(row[0])
                if not isinstance(payload, dict) or payload.get('version') != 1 or not isinstance(payload.get('items'), list) or len(payload['items']) > self.max_items:
                    raise InventoryCacheError('Invalid cache format')
                items = tuple(self._decode(x) for x in payload['items'])
                if any(x.mode.value != query.mode or
                       x.observed_at.astimezone(timezone.utc) > now or
                       x.observed_at.astimezone(timezone.utc) + timedelta(seconds=self.ttl_seconds) <= now
                       for x in items):
                    raise InventoryCacheError('Stale cached inventory')
                return items
            except (ValueError, TypeError, KeyError, OverflowError, InventoryCacheError):
                db.execute('DELETE FROM inventory_cache WHERE cache_key=?', (key,))
                return None

    def cleanup(self):
        now = self._now().isoformat()
        with self._connect() as db:
            return db.execute('DELETE FROM inventory_cache WHERE expires_at<=?', (now,)).rowcount

    @staticmethod
    def _validate_claim(owner, lease_seconds=None):
        if not isinstance(owner, str) or not 1 <= len(owner) <= 128 or not all(
                c.isascii() and (c.isalnum() or c in '-_.') for c in owner):
            raise InventoryCacheError('Invalid claim owner')
        if lease_seconds is not None and (type(lease_seconds) is not int or
                                          not 1 <= lease_seconds <= 120):
            raise InventoryCacheError('Invalid lease duration')

    def try_claim(self, provider, query, owner, *, lease_seconds=15):
        """Atomically claim a query across processes. No credit is reserved here.

        Lease expiry permits recovery after a crash. Caller must recheck cache
        after winning and must not treat this as a complete provider guard.
        """
        self._validate_claim(owner, lease_seconds)
        key = self._key(provider, query)
        now = self._now()
        expiry = (now + timedelta(seconds=lease_seconds)).isoformat()
        with self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM inventory_claims WHERE cache_key=? AND expires_at<=?',
                       (key, now.isoformat()))
            cursor = db.execute('INSERT OR IGNORE INTO inventory_claims '
                                '(cache_key,owner,expires_at) VALUES(?,?,?)',
                                (key, owner, expiry))
            return cursor.rowcount == 1

    def release_claim(self, provider, query, owner):
        """Release only the matching owner's lease; never another worker's."""
        self._validate_claim(owner)
        key = self._key(provider, query)
        with self._connect() as db:
            cursor = db.execute('DELETE FROM inventory_claims '
                                'WHERE cache_key=? AND owner=?', (key, owner))
            return cursor.rowcount == 1


# ROUTEWISE_4F_PHASE_C_OBSERVATIONS
class SQLiteBusTerminalObservations:
    """Read-only review queue backed by bounded, untrusted provider observations.

    No mapping, canonical stop ID, or routing authorization is stored here.
    Counts are observation events, not independent evidence of a real terminal.
    """
    def __init__(self, path, *, max_items=2000, clock=None):
        if type(max_items) is not int or not 1 <= max_items <= 10000:
            raise InventoryCacheError('Invalid terminal observation bound')
        if clock is not None and not callable(clock):
            raise InventoryCacheError('Invalid observation clock')
        self.path = Path(path)
        if not str(path).strip() or self.path.is_dir():
            raise InventoryCacheError('Invalid observation database path')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_items = max_items
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        with sqlite3.connect(self.path, timeout=5) as db:
            db.execute('CREATE TABLE IF NOT EXISTS bus_terminal_observations ('
                       'provisional_key TEXT PRIMARY KEY, city TEXT NOT NULL, '
                       'provider_point TEXT NOT NULL, status TEXT NOT NULL, '
                       'first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, '
                       'observations INTEGER NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS bus_terminal_observations_last_seen '
                       'ON bus_terminal_observations(last_seen)')
            # ROUTEWISE_4F_PHASE_D_REVIEW
            db.execute('CREATE TABLE IF NOT EXISTS bus_terminal_reviews ('
                       'provisional_key TEXT PRIMARY KEY, decision TEXT NOT NULL, '
                       'reviewer TEXT NOT NULL, evidence TEXT NOT NULL, '
                       'stop_id TEXT, reviewed_at TEXT NOT NULL)')

    def observe(self, identity):
        from .bus_identity_bridge import BusTerminalIdentity
        if not isinstance(identity, BusTerminalIdentity):
            raise InventoryCacheError('BusTerminalIdentity required')
        # Only provisional observations belong in this review queue.
        if identity.status != 'PROVISIONAL':
            return False
        key = identity.provisional_key
        if (not isinstance(key, str) or not key.startswith('abhibus:provisional:') or
                len(key) != len('abhibus:provisional:') + 64 or
                any(ch not in '0123456789abcdef' for ch in key.split(':')[-1])):
            raise InventoryCacheError('Invalid provisional terminal key')
        if (not isinstance(identity.city, str) or not isinstance(identity.provider_point, str)
                or not 1 <= len(identity.city.strip()) <= 256
                or not 1 <= len(identity.provider_point.strip()) <= 256):
            raise InventoryCacheError('Invalid terminal observation')
        now = self.clock()
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise InventoryCacheError('Timezone-aware observation clock required')
        stamp = now.astimezone(timezone.utc).isoformat()
        with sqlite3.connect(self.path, timeout=5) as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT city, provider_point FROM bus_terminal_observations '
                                  'WHERE provisional_key=?', (key,)).fetchone()
            if existing is not None:
                if (existing[0].strip().casefold() != identity.city.strip().casefold() or
                        existing[1].strip().casefold() != identity.provider_point.strip().casefold()):
                    raise InventoryCacheError('Conflicting provisional identity')
                db.execute('UPDATE bus_terminal_observations SET last_seen=?, '
                           'observations=observations+1 WHERE provisional_key=?', (stamp, key))
                return True
            count = db.execute('SELECT COUNT(*) FROM bus_terminal_observations').fetchone()[0]
            if count >= self.max_items:
                # Fail closed rather than silently discarding or evicting review evidence.
                raise InventoryCacheError('Terminal observation store capacity reached')
            db.execute('INSERT INTO bus_terminal_observations '
                       '(provisional_key,city,provider_point,status,first_seen,last_seen,observations) '
                       'VALUES(?,?,?,?,?,?,?)',
                       (key, identity.city.strip(), identity.provider_point.strip(),
                        'PROVISIONAL', stamp, stamp, 1))
        return True

    def list_pending(self, *, limit=100):
        if type(limit) is not int or not 1 <= limit <= 200:
            raise InventoryCacheError('Invalid review list limit')
        with sqlite3.connect(self.path, timeout=5) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute('SELECT provisional_key,city,provider_point,status,first_seen,'
                              'last_seen,observations FROM bus_terminal_observations '
                              'WHERE NOT EXISTS (SELECT 1 FROM bus_terminal_reviews r '
                              'WHERE r.provisional_key=bus_terminal_observations.provisional_key) '
                              'ORDER BY last_seen DESC, provisional_key LIMIT ?', (limit,)).fetchall()
        return tuple(dict(row) for row in rows)


    def decide(self, provisional_key, *, decision, reviewer, evidence, registry=None,
               stop_id=None, reviewed_mappings=None):
        """Record one irreversible human review decision.

        Approval validates a pre-existing BUS stop, but does NOT update the
        registry, mapping config, query planner, or adapter. Review evidence
        must come from an independent human process, not observation counts.
        """
        from .location_registry import LocationRegistry, LocationResolutionError
        if decision not in ('APPROVED', 'REJECTED'):
            raise InventoryCacheError('Invalid terminal review decision')
        if (not isinstance(reviewer, str) or not 1 <= len(reviewer.strip()) <= 120
                or not isinstance(evidence, str) or not 12 <= len(evidence.strip()) <= 2000):
            raise InventoryCacheError('Reviewer and meaningful evidence required')
        if not isinstance(provisional_key, str) or len(provisional_key) != 84 or not provisional_key.startswith('abhibus:provisional:'):
            raise InventoryCacheError('Invalid review identity')
        if decision == 'APPROVED':
            if not isinstance(registry, LocationRegistry) or not isinstance(stop_id, str):
                raise InventoryCacheError('Existing reviewed registry stop required')
            if not isinstance(reviewed_mappings, dict):
                raise InventoryCacheError('Reviewed mapping snapshot required')
        elif stop_id is not None:
            raise InventoryCacheError('Rejected review cannot assign a stop')
        now = self.clock()
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise InventoryCacheError('Timezone-aware observation clock required')
        with sqlite3.connect(self.path, timeout=5) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT city,provider_point FROM bus_terminal_observations '
                             'WHERE provisional_key=?', (provisional_key,)).fetchone()
            if row is None:
                raise InventoryCacheError('Unknown provisional observation')
            city, point = row
            if decision == 'APPROVED':
                try:
                    stop = registry.stop(stop_id)
                except LocationResolutionError as exc:
                    raise InventoryCacheError('Unknown registry stop') from exc
                if stop.mode != 'BUS' or stop.city.strip().casefold() != city.strip().casefold():
                    raise InventoryCacheError('BUS stop in same city required')
                # Exact key collisions cannot be overridden by this review.
                for (mapped_city, mapped_point), mapped_stop in reviewed_mappings.items():
                    if (mapped_city.strip().casefold(), mapped_point.strip().casefold()) == (city.strip().casefold(), point.strip().casefold()):
                        raise InventoryCacheError('Terminal already mapped; reconcile manually')
                    if mapped_stop.strip().casefold() == stop.stop_id.strip().casefold():
                        raise InventoryCacheError('Stop already assigned to another provider label')
                stop_id = stop.stop_id
            try:
                db.execute('INSERT INTO bus_terminal_reviews '
                           '(provisional_key,decision,reviewer,evidence,stop_id,reviewed_at) '
                           'VALUES(?,?,?,?,?,?)',
                           (provisional_key, decision, reviewer.strip(), evidence.strip(),
                            stop_id, now.astimezone(timezone.utc).isoformat()))
            except sqlite3.IntegrityError as exc:
                raise InventoryCacheError('Terminal review already decided') from exc
        return True

    def list_decisions(self, *, limit=100):
        if type(limit) is not int or not 1 <= limit <= 200:
            raise InventoryCacheError('Invalid review limit')
        with sqlite3.connect(self.path, timeout=5) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute('SELECT r.provisional_key,r.decision,r.reviewer,r.evidence,'
                              'r.stop_id,r.reviewed_at,o.city,o.provider_point '
                              'FROM bus_terminal_reviews r JOIN bus_terminal_observations o '
                              'ON o.provisional_key=r.provisional_key '
                              'ORDER BY r.reviewed_at DESC,r.provisional_key LIMIT ?', (limit,)).fetchall()
        return tuple(dict(row) for row in rows)

    def mapping_proposals(self, *, limit=100):
        """Export reviewed mapping candidates, never activate them."""
        return tuple({'city': row['city'], 'point': row['provider_point'],
                      'stop_id': row['stop_id'], 'provisional_key': row['provisional_key']}
                     for row in self.list_decisions(limit=limit)
                     if row['decision'] == 'APPROVED')
