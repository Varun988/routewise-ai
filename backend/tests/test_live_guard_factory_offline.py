"""No-network live guard configuration contracts."""
import pytest
from routewise.live_guard_factory import make_persistent_live_guard
from routewise.provider_query_planner import ProviderQuery
from routewise.providers.budget import BudgetExceeded
from datetime import date


def test_live_factory_requires_explicit_optin(tmp_path,monkeypatch):
    path=tmp_path/'ledger.sqlite';path.touch()
    monkeypatch.delenv('ROUTEWISE_LIVE_ENABLED',raising=False)
    with pytest.raises(ValueError,match='opt-in'):
        make_persistent_live_guard(ledger_path=path,search_id='s',enabled=True)


def test_live_guard_uses_shared_ledger_for_all_modes(tmp_path,monkeypatch):
    path=tmp_path/'ledger.sqlite';path.touch()
    monkeypatch.setenv('ROUTEWISE_LIVE_ENABLED','1')
    guard=make_persistent_live_guard(ledger_path=path,search_id='s',enabled=True,
        max_calls_per_search=2,max_calls_daily=2,max_calls_monthly=2)
    assert set(guard.policies)=={'rail','bus','kiwi'}
    q=ProviderQuery('TRAIN','SBC','NDLS',date(2027,1,5),False)
    guard.run('rail',q,lambda query: 'SYNTHETIC')
    q2=ProviderQuery('BUS','SBC','NDLS',date(2027,1,5),False)
    guard.run('bus',q2,lambda query: 'SYNTHETIC')
    q3=ProviderQuery('FLIGHT','BLR','DEL',date(2027,1,5),False)
    with pytest.raises(BudgetExceeded):
        guard.run('kiwi',q3,lambda query: 'SYNTHETIC')
