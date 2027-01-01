"""C5.2 SQLite optimistic concurrency and evidence fencing tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import pytest
from routewise.session_store import SQLiteSessions,SessionConflict

def test_revision_and_stale_update_rejected():
    with TemporaryDirectory() as tmp:
        s=SQLiteSessions(Path(tmp)/'s.sqlite')
        key=s.save(None,{'priority':'CHEAPEST'})
        first,rev=s.read_with_revision(key)
        assert rev==1 and first['priority']=='CHEAPEST'
        s.save(key,{'priority':'FASTEST'},expected_revision=rev)
        with pytest.raises(SessionConflict):s.save(key,{'priority':'CHEAPEST'},expected_revision=rev)
        assert s.read(key)['priority']=='FASTEST'

def test_evidence_write_rejected_after_intent_change():
    with TemporaryDirectory() as tmp:
        s=SQLiteSessions(Path(tmp)/'s.sqlite')
        old={'origin':'Bengaluru','priority':'CHEAPEST'}
        key=s.save(None,old)
        s.save(key,{'origin':'Bengaluru','priority':'FASTEST'})
        with pytest.raises(SessionConflict):s.save_evidence(key,old,{'routes':[]})
        assert s.read_evidence(key,old) is None

def test_legacy_save_and_migration():
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'s.sqlite'
        s=SQLiteSessions(path)
        key=s.save(None,{'origin':'Delhi'})
        s.save(key,{'origin':'Mumbai'})
        assert SQLiteSessions(path).read_with_revision(key)[1]==2
