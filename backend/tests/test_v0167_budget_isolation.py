"""v0.16.7: budget policy, atomic reservations, mock/live isolation."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import pytest
from routewise.providers.budget import BudgetExceeded
from routewise.providers.live_budget_policy import make_live_rail_ledger


def test_live_policy_rejects_missing_or_relative_ledger(tmp_path):
    with pytest.raises(ValueError):
        make_live_rail_ledger('relative-ledger.sqlite')
    with pytest.raises(ValueError):
        make_live_rail_ledger(tmp_path / 'missing.sqlite')


def test_live_policy_limits_are_shared_and_atomic(tmp_path):
    file = tmp_path / 'live.sqlite'
    file.touch()
    ledger = make_live_rail_ledger(file)
    assert ledger.limits == (12, 12, 60, 60, 600, 600)
    def attempt(i):
        try:
            make_live_rail_ledger(file).reserve('search-' + str(i), provider='train')
            return True
        except BudgetExceeded:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(75)))
    assert sum(results) == 60
    with sqlite3.connect(file) as db:
        assert db.execute("SELECT COUNT(*) FROM reservations WHERE provider='train'").fetchone()[0] == 60


def test_synthetic_pipeline_never_imports_persistent_ledger():
    import inspect
    from routewise import validated_pipeline
    source = inspect.getsource(validated_pipeline)
    assert 'PersistentCreditLedger(' not in source
    assert 'ROUTEWISE_PROVIDER_LEDGER_DB' not in source
