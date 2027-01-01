from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.provider_query_planner import ProviderQuery
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.api.live_startup import _cache_namespace

NOW = datetime.now(timezone.utc).replace(microsecond=0)

def q():
    return ProviderQuery('BUS', 'AAA', 'BBB', date(2027, 1, 20), False)

def preview():
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B-1', 'STOP-A', 'STOP-B',
                         NOW + timedelta(days=19), NOW + timedelta(days=19, hours=8),
                         100000, NOW, availability_status='UNCONFIRMED')

def test_different_namespaces_never_share_inventory():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'inventory.sqlite'
        a = SQLiteInventoryCache(path, namespace='reviewed-config-a', clock=lambda: NOW)
        b = SQLiteInventoryCache(path, namespace='reviewed-config-b', clock=lambda: NOW)
        a.put('bus', q(), (preview(),))
        assert b.get('bus', q()) is None
        assert a.get('bus', q()) == (preview(),)

def test_same_namespace_reuses_inventory_across_instances():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'inventory.sqlite'
        a = SQLiteInventoryCache(path, namespace='reviewed-config-a', clock=lambda: NOW)
        a.put('bus', q(), (preview(),))
        b = SQLiteInventoryCache(path, namespace='reviewed-config-a', clock=lambda: NOW)
        assert b.get('bus', q()) == (preview(),)

def test_reviewed_bus_file_change_invalidates_namespace():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'bus.json'
        path.write_text('{"selections":[]}', encoding='utf-8')
        settings = SimpleNamespace(routewise_reviewed_bus_config=str(path),
            routewise_v2_config_path='', routewise_enable_kiwi=False,
            routewise_multi_terminal_enabled=False)
        first = _cache_namespace(settings)
        path.write_text('{"selections":[1]}', encoding='utf-8')
        assert _cache_namespace(settings) != first

def test_namespace_is_stable_and_no_secrets_in_identifier():
    settings = SimpleNamespace(routewise_reviewed_bus_config='',
        routewise_v2_config_path='', routewise_enable_kiwi=True,
        routewise_multi_terminal_enabled=False)
    first = _cache_namespace(settings)
    assert first == _cache_namespace(settings)
    assert len(first) == 64
    assert all(c in '0123456789abcdef' for c in first)
