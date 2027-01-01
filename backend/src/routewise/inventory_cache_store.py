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
