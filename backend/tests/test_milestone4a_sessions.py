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


# ROUTEWISE_EVIDENCE_B1
def test_evidence_persists_sanitized_and_is_intent_bound():
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/'s.sqlite'
        store=SQLiteSessions(path)
        intent={'origin':'Delhi','destination':'Ahmedabad','departure_date':'2027-01-05'}
        key=store.save(None,intent)
        store.save_evidence(key,intent,{'routes':[{'total_fare_paise':120000,'duration_minutes':180,
            'legs':[{'mode':'TRAIN','service_id':'12958','origin_stop':'rail:NDLS',
                     'destination_stop':'rail:SBIB','raw_token':'DO_NOT_STORE'}]}],
            'rail_discovery':[{'kind':'TRAIN','train_number':'12958',
                'availability_exclusion':'WAITLIST','availability_category':'WAITLIST',
                'raw_response':'DO_NOT_STORE'}],
            'provider_coverage':{'outcome_counts':{'NO_ELIGIBLE_INVENTORY':1}},
            'credentials':'DO_NOT_STORE'})
        other=SQLiteSessions(path)
        snapshot=other.read_evidence(key,intent)
        assert snapshot['routes'][0]['duration_minutes']==180
        assert snapshot['rail_discovery'][0]['availability_exclusion']=='WAITLIST'
        assert 'DO_NOT_STORE' not in str(snapshot)
        assert other.read_evidence(key,{**intent,'departure_date':'2027-01-06'}) is None
        assert other.read_evidence('f'*32,intent) is None

def test_evidence_expires_independently_of_intent():
    with TemporaryDirectory() as tmp:
        now=[datetime(2027,1,1,tzinfo=timezone.utc)]
        store=SQLiteSessions(Path(tmp)/'s.sqlite',clock=lambda:now[0])
        key=store.save(None,{'origin':'Delhi'})
        store.save_evidence(key,{'origin':'Delhi'},{'routes':[]},ttl_seconds=60)
        now[0]+=timedelta(seconds=61)
        assert store.exists(key)
        assert store.read_evidence(key,{'origin':'Delhi'}) is None
        assert store.cleanup()==0

def test_evidence_unknown_session_and_invalid_ttl():
    with TemporaryDirectory() as tmp:
        store=SQLiteSessions(Path(tmp)/'s.sqlite')
        with pytest.raises(ValueError):store.save_evidence('f'*32,{}, {'routes':[]})
        key=store.save(None,{})
        with pytest.raises(ValueError):store.save_evidence(key,{}, {'routes':[]},ttl_seconds=5)
