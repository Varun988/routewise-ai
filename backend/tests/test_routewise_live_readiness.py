"""Offline readiness tests: never call real providers."""
import sqlite3
import pytest
from routewise_live_readiness import initialize_ledger, readiness


class FakeLedger:
    def __init__(self,path,**kwargs):
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE budget_test(id TEXT PRIMARY KEY)')
    def snapshot(self,search_id,provider='generic'):
        return {'calls':0}


def test_ledger_is_created_and_existing_file_preserved(tmp_path):
    path=tmp_path/'budget.sqlite'
    result=initialize_ledger(path,ledger_factory=FakeLedger)
    assert result['integrity']=='ok'
    assert result['credits_reserved']==0
    before=path.read_bytes()
    with pytest.raises(FileExistsError):
        initialize_ledger(path,ledger_factory=FakeLedger)
    assert path.read_bytes()==before


def test_missing_directory_fails_closed(tmp_path):
    with pytest.raises(ValueError,match='parent'):
        initialize_ledger(tmp_path/'missing'/'budget.sqlite',ledger_factory=FakeLedger)


def test_readiness_does_not_expose_secrets(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_RAIL_API_KEY','SECRET_SHOULD_NOT_LEAK')
    result=readiness()
    assert result['configured']['ROUTEWISE_RAIL_API_KEY'] is True
    assert 'SECRET_SHOULD_NOT_LEAK' not in str(result)
