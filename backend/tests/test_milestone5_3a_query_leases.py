from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import pytest
from routewise.inventory_cache_store import SQLiteInventoryCache, InventoryCacheError
from routewise.provider_query_planner import ProviderQuery

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)

def q():
    return ProviderQuery('BUS', 'AAA', 'BBB', date(2027, 1, 20), False)

def test_only_one_competing_claim_wins():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'db.sqlite'
        start = Barrier(8)
        def worker(i):
            store = SQLiteInventoryCache(path, clock=lambda: NOW)
            start.wait(timeout=5)
            return store.try_claim('bus', q(), f'worker-{i}', lease_seconds=15)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(worker, range(8)))
        assert sum(results) == 1

def test_only_owner_can_release():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        assert store.try_claim('bus', q(), 'owner-a')
        assert not store.release_claim('bus', q(), 'owner-b')
        assert not store.try_claim('bus', q(), 'owner-b')
        assert store.release_claim('bus', q(), 'owner-a')
        assert store.try_claim('bus', q(), 'owner-b')

def test_expired_claim_can_be_recovered():
    with TemporaryDirectory() as tmp:
        current = [NOW]
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: current[0])
        assert store.try_claim('bus', q(), 'owner-a', lease_seconds=2)
        current[0] += timedelta(seconds=3)
        assert store.try_claim('bus', q(), 'owner-b', lease_seconds=2)
        assert not store.release_claim('bus', q(), 'owner-a')

def test_invalid_claim_arguments_fail_closed():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        with pytest.raises(InventoryCacheError):
            store.try_claim('bus', q(), '', lease_seconds=5)
        with pytest.raises(InventoryCacheError):
            store.try_claim('bus', q(), 'owner', lease_seconds=0)
