from datetime import date, datetime, timedelta, timezone
from tempfile import TemporaryDirectory
from pathlib import Path
import sqlite3
import pytest
from routewise.inventory_cache_store import SQLiteInventoryCache, InventoryCacheError
from routewise.provider_query_planner import ProviderQuery
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)

def query(day=5, tentative=False):
    return ProviderQuery('BUS', 'bengaluru', 'delhi', date(2027, 1, day), tentative)

def preview(observed=NOW):
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B-1', 'STOP-A', 'STOP-B',
                         NOW + timedelta(days=4), NOW + timedelta(days=4, hours=8),
                         150000, observed, availability_status='UNCONFIRMED')

def test_round_trip_across_instances():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'inventory.sqlite'
        a = SQLiteInventoryCache(path, clock=lambda: NOW)
        a.put('bus', query(), (preview(),))
        b = SQLiteInventoryCache(path, clock=lambda: NOW + timedelta(seconds=20))
        assert b.get('bus', query()) == (preview(),)
        assert b.get('bus', query(tentative=True)) == (preview(),)

def test_expiration_uses_observation_age_not_new_write_time():
    with TemporaryDirectory() as tmp:
        now = NOW + timedelta(seconds=50)
        cache = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', ttl_seconds=60, clock=lambda: now)
        cache.put('bus', query(), (preview(),))
        later = SQLiteInventoryCache(cache.path, ttl_seconds=60, clock=lambda: NOW + timedelta(seconds=61))
        assert later.get('bus', query()) is None

def test_different_dates_are_isolated():
    with TemporaryDirectory() as tmp:
        cache = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        cache.put('bus', query(), (preview(),))
        assert cache.get('bus', query(6)) is None

def test_stale_and_invalid_batches_fail_closed():
    with TemporaryDirectory() as tmp:
        cache = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        with pytest.raises(InventoryCacheError):
            cache.put('bus', query(), (preview(NOW - timedelta(minutes=2)),))
        with pytest.raises(InventoryCacheError):
            cache.put('bus', query(), ('raw provider response',))
        with pytest.raises(InventoryCacheError):
            cache.put('bus', query(), [preview()] * 201)

def test_corrupt_payload_is_rejected():
    with TemporaryDirectory() as tmp:
        cache = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        cache.put('bus', query(), (preview(),))
        with sqlite3.connect(cache.path) as db:
            db.execute('UPDATE inventory_cache SET payload=?', ('{"version":1,"items":[{"verified":true}]}',))
        assert cache.get('bus', query()) is None
