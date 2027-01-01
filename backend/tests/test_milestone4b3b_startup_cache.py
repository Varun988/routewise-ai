from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import pytest
from routewise.api.live_startup import _make_inventory_cache
from routewise.core.config import get_settings
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_query_planner import ProviderQuery
from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

NOW = datetime.now(timezone.utc).replace(microsecond=0)

def test_cache_factory_disabled_by_default():
    settings = get_settings().model_copy(update={'routewise_inventory_cache_db': ''})
    assert _make_inventory_cache(settings) is None

def test_cache_factory_requires_absolute_path():
    settings = get_settings().model_copy(update={'routewise_inventory_cache_db': 'relative.sqlite'})
    with pytest.raises(ValueError, match='absolute'):
        _make_inventory_cache(settings)

def test_cache_factory_creates_opt_in_store():
    with TemporaryDirectory() as tmp:
        path = str(Path(tmp) / 'inventory.sqlite')
        settings = get_settings().model_copy(update={'routewise_inventory_cache_db': path,
                                                      'routewise_inventory_cache_ttl_seconds': 60})
        store = _make_inventory_cache(settings)
        assert isinstance(store, SQLiteInventoryCache)
        assert Path(path).is_file()

def test_rail_is_never_reused_from_persistent_inventory_cache():
    with TemporaryDirectory() as tmp:
        store = SQLiteInventoryCache(Path(tmp) / 'inventory.sqlite', clock=lambda: NOW)
        q = ProviderQuery('TRAIN', 'AAA', 'BBB', date(2027, 1, 5), False)
        item = OptionPreview(Mode.TRAIN, 'RAIL', 'T-1', 'STA', 'STB',
                             NOW + timedelta(days=5), NOW + timedelta(days=5, hours=8),
                             100000, NOW, availability_status='UNCONFIRMED')
        store.put('rail', q, (item,))
        guard = ProviderGuard({'rail': GuardPolicy(max_calls_per_window=20)},
                              enabled=True, inventory_cache=store)
        calls = []
        def executor(query):
            calls.append(query)
            return (item,)
        result = guard.run('rail', q, executor)
        assert not result.from_cache
        assert len(calls) == 1
