"""Offline persistent budget enforcement across independent guards."""
from datetime import date
import pytest
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_query_planner import ProviderQuery
from routewise.providers.persistent_budget import PersistentCreditLedger
from routewise.providers.budget import BudgetExceeded

DAY=date(2027,1,5)

def test_guards_share_atomic_sqlite_budget_and_cache_does_not_charge(tmp_path):
    path=tmp_path/'shared.sqlite'
    ledger=PersistentCreditLedger(path,max_calls_per_search=2,
        max_credits_per_search=2,max_calls_daily=2,max_credits_daily=2,
        max_calls_monthly=2,max_credits_monthly=2)
    policy={'rail':GuardPolicy(max_calls_per_window=10,max_calls_per_session=10)}
    a=ProviderGuard(policy,enabled=True,persistent_ledger=ledger,search_id='search-1')
    b=ProviderGuard(policy,enabled=True,persistent_ledger=ledger,search_id='search-2')
    q1=ProviderQuery('TRAIN','SBC','NDLS',DAY,False)
    q2=ProviderQuery('TRAIN','YPR','NDLS',DAY,False)
    q3=ProviderQuery('TRAIN','MMCT','NDLS',DAY,False)
    calls=[]
    def execute(q):
        calls.append(q)
        return ('SYNTHETIC',)
    assert not a.run('rail',q1,execute).from_cache
    assert a.run('rail',q1,execute).from_cache
    assert not b.run('rail',q2,execute).from_cache
    with pytest.raises(BudgetExceeded):
        a.run('rail',q3,execute)
    assert len(calls)==2

def test_guard_fails_closed_if_ledger_config_incomplete():
    with pytest.raises(ValueError):
        ProviderGuard({'rail':GuardPolicy()},enabled=True,search_id='search-1')
