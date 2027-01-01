"""Offline persistent guard tests: no live provider calls."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import pytest
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_query_planner import ProviderQuery
from routewise.providers.persistent_budget import PersistentCreditLedger
from routewise.providers.budget import BudgetExceeded


def query(mode, destination):
    return ProviderQuery(mode, 'AAA', destination, date(2027, 1, 5), False)


def test_scoped_bus_and_kiwi_reserve_but_rail_does_not():
    with TemporaryDirectory() as tmp:
        ledger = PersistentCreditLedger(Path(tmp) / 'budget.db', max_calls_per_search=2,
            max_credits_per_search=2, max_calls_daily=10, max_credits_daily=10,
            max_calls_monthly=10, max_credits_monthly=10)
        guard = ProviderGuard({name: GuardPolicy(max_calls_per_window=20,
            max_calls_per_session=20) for name in ('bus', 'kiwi', 'rail')}, enabled=True,
            persistent_ledger=ledger, search_id='fallback',
            persistent_providers=frozenset(('bus', 'kiwi')))
        calls = []
        def executor(q):
            calls.append(q)
            return 'ok'
        with guard.search_scope('request-one'):
            guard.run('bus', query('BUS', 'BBB'), executor)
            guard.run('rail', query('TRAIN', 'CCC'), executor)
        assert ledger.snapshot('request-one', 'bus')[0].calls == 1
        assert ledger.snapshot('request-one', 'rail')[1].calls == 0
        with guard.search_scope('request-two'):
            guard.run('kiwi', query('FLIGHT', 'DDD'), executor)
        assert ledger.snapshot('request-two', 'kiwi')[0].calls == 1
        assert ledger.snapshot('fallback', 'bus')[0].calls == 0
        with guard.search_scope('request-three'):
            assert guard.run('bus', query('BUS', 'BBB'), executor).from_cache
        assert ledger.snapshot('request-three', 'bus')[0].calls == 0


def test_exhausted_persistent_budget_prevents_executor():
    with TemporaryDirectory() as tmp:
        ledger = PersistentCreditLedger(Path(tmp) / 'budget.db', max_calls_per_search=1,
            max_credits_per_search=1, max_calls_daily=10, max_credits_daily=10,
            max_calls_monthly=10, max_credits_monthly=10)
        guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20,
            max_calls_per_session=20)}, enabled=True, persistent_ledger=ledger,
            search_id='fallback', persistent_providers=frozenset(('bus',)))
        calls = []
        with guard.search_scope('request-one'):
            guard.run('bus', query('BUS', 'BBB'), lambda q: calls.append(q) or 'ok')
            with pytest.raises(BudgetExceeded):
                guard.run('bus', query('BUS', 'CCC'), lambda q: calls.append(q) or 'ok')
        assert len(calls) == 1
