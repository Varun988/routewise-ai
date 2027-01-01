from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
from time import sleep
import pytest
from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.provider_guard import ProviderGuard, GuardPolicy, GuardError
from routewise.provider_query_planner import ProviderQuery
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode


def query():
    return ProviderQuery('BUS', 'AAA', 'BBB', date(2027, 1, 20), False)

def preview():
    now = datetime.now(timezone.utc) - timedelta(seconds=1)
    dep = datetime(2027, 1, 20, 8, tzinfo=timezone.utc)
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B-1', 'STA', 'STB',
                         dep, dep + timedelta(hours=8), 100000, now,
                         availability_status='UNCONFIRMED')

def guard(store):
    return ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20)},
                         enabled=True, inventory_cache=store)

def test_two_guard_instances_deduplicate_simultaneous_calls():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'inventory.sqlite'
        start = Barrier(2)
        calls = []
        lock = Lock()
        def execute(q):
            with lock:
                calls.append(q)
            sleep(0.15)
            return (preview(),)
        def worker(_):
            g = guard(SQLiteInventoryCache(path))
            start.wait(timeout=5)
            return g.run('bus', query(), execute)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(worker, range(2)))
        assert len(calls) == 1
        assert sum(x.from_cache for x in (a,b)) == 1


def test_competing_worker_times_out_without_spending_credit():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite')
        assert store.try_claim('bus', query(), 'other-worker', lease_seconds=15)
        g = guard(store)
        calls = []
        with pytest.raises(GuardError, match='in progress'):
            g.run('bus', query(), lambda q: calls.append(q))
        assert calls == []
        assert g.total['bus'] == 0


def test_expired_owner_cannot_persist_stale_inventory():
    with TemporaryDirectory() as tmp:
        now = [datetime.now(timezone.utc)]
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite', clock=lambda: now[0])
        assert store.try_claim('bus', query(), 'owner-a', lease_seconds=2)
        now[0] += timedelta(seconds=3)
        assert store.try_claim('bus', query(), 'owner-b', lease_seconds=10)
        assert store.put('bus', query(), (preview(),), claim_owner='owner-a') is False
        assert store.get('bus', query()) is None
