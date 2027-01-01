from datetime import datetime, timezone, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
import pytest
from routewise.session_store import SQLiteSessions

def test_survives_reopen():
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'sessions.sqlite'
        a=SQLiteSessions(path)
        key=a.save(None,{'origin':'Bengaluru'})
        b=SQLiteSessions(path)
        assert b.exists(key) and b.read(key)=={'origin':'Bengaluru'}

def test_update_same_session():
    with TemporaryDirectory() as tmp:
        s=SQLiteSessions(Path(tmp)/'s.sqlite')
        key=s.save(None,{'priority':'CHEAPEST'})
        assert s.save(key,{'priority':'FASTEST'})==key
        assert s.read(key)['priority']=='FASTEST'

def test_expiry_and_cleanup():
    with TemporaryDirectory() as tmp:
        now=[datetime(2027,1,1,tzinfo=timezone.utc)]
        s=SQLiteSessions(Path(tmp)/'s.sqlite',ttl_seconds=60,clock=lambda:now[0])
        key=s.save(None,{'origin':'Delhi'})
        now[0]+=timedelta(seconds=61)
        assert not s.exists(key) and s.read(key)=={}
        assert s.cleanup()==1

def test_unknown_id_rejected():
    with TemporaryDirectory() as tmp:
        s=SQLiteSessions(Path(tmp)/'s.sqlite')
        assert not s.exists('invalid')
        with pytest.raises(ValueError):s.save('f'*32,{'origin':'Delhi'})

def test_payload_limit():
    with TemporaryDirectory() as tmp:
        s=SQLiteSessions(Path(tmp)/'s.sqlite')
        with pytest.raises(ValueError):s.save(None,{'message':'x'*20000})
