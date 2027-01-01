from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from routewise.provider_guard import ProviderGuard, GuardPolicy, GuardError
from routewise.provider_query_planner import ProviderQuery
from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

NOW = datetime.now(timezone.utc).replace(microsecond=0)

def query():
    return ProviderQuery('BUS', 'AAA', 'BBB', date(2027, 1, 5), False)

def preview(now=NOW):
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B-1', 'STOP-1', 'STOP-2',
                         NOW + timedelta(days=5), NOW + timedelta(days=5, hours=8),
                         100000, now, availability_status='UNCONFIRMED')

def guard(cache=None):
    return ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20, cache_ttl_seconds=120)},
                         enabled=True, inventory_cache=cache)

def test_reuse_across_guard_instances_without_executor():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', ttl_seconds=60, clock=lambda: NOW)
        calls = []
        def execute(q):
            calls.append(q)
            return (preview(),)
        first = guard(store).run('bus', query(), execute)
        second = guard(store).run('bus', query(), execute)
        assert not first.from_cache and second.from_cache
        assert len(calls) == 1

def test_expired_persistent_entry_forces_new_execution():
    with TemporaryDirectory() as tmp:
        current = [NOW]
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', ttl_seconds=60, clock=lambda: current[0])
        g = guard(store)
        calls = []
        def execute(q):
            calls.append(q)
            return (preview(current[0]),)
        assert not g.run('bus', query(), execute).from_cache
        current[0] += timedelta(seconds=61)
        assert not g.run('bus', query(), execute).from_cache
        assert len(calls) == 2

def test_cache_never_bypasses_open_circuit():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        g = guard(store)
        g.run('bus', query(), lambda q: (preview(),))
        g.open_until['bus'] = g.clock() + 1000
        try:
            g.run('bus', query(), lambda q: (_ for _ in ()).throw(AssertionError()))
        except GuardError as exc:
            assert str(exc) == 'Circuit open'
        else:
            raise AssertionError('Circuit should block cache')

def test_default_guard_has_no_persistent_cache():
    g = guard()
    assert g.inventory_cache is None

def test_non_inventory_values_are_not_persisted():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'db.sqlite', clock=lambda: NOW)
        g = guard(store)
        assert g.run('bus', query(), lambda q: 'legacy').value == 'legacy'
        assert store.get('bus', query()) is None
