'''Offline service traversal regression tests.'''
import sqlite3
import pytest
from routewise_rail_service_traversal import find_direct_services


def fixture(tmp_path):
    path = tmp_path / 'graph.sqlite'
    with sqlite3.connect(path) as db:
        db.executescript('''
            CREATE TABLE stop_classifications(train_number TEXT, sequence INTEGER,
                station_code TEXT, classification TEXT, dwell_minutes INTEGER);
            CREATE TABLE edges(origin TEXT,destination TEXT,service_id TEXT,mode TEXT,status TEXT);
        ''')
        stops = [
            ('12723',1,'AAA','ORIGIN_UNVERIFIED',None),
            ('12723',2,'PASS','PASS_THROUGH_OR_AMBIGUOUS',None),
            ('12723',3,'MID','POTENTIAL_STOP_UNVERIFIED',5),
            ('12723',4,'DDD','DESTINATION_UNVERIFIED',None),
            ('99999',1,'AAA','ORIGIN_UNVERIFIED',None),
            ('99999',2,'DDD','DESTINATION_UNVERIFIED',None),
        ]
        db.executemany('INSERT INTO stop_classifications VALUES (?,?,?,?,?)', stops)
        db.executemany('INSERT INTO edges VALUES (?,?,?,?,?)', [
            ('rail:AAA','rail:MID','12723','TRAIN','STATIC_UNVERIFIED'),
            ('rail:MID','rail:DDD','12723','TRAIN','STATIC_UNVERIFIED'),
            # Deliberately missing edge for service 99999
        ])
    return path


def test_continuous_same_train_and_pass_through_rejected(tmp_path):
    path = fixture(tmp_path)
    result = find_direct_services(path,'aaa','ddd')
    assert [x['train_number'] for x in result] == ['12723']
    assert result[0]['traversed_edges'] == 2
    assert result[0]['boarding_verified'] is False
    assert find_direct_services(path,'PASS','DDD') == []
    assert find_direct_services(path,'DDD','AAA') == []
    assert find_direct_services(path,'AAA','MID')[0]['train_number'] == '12723'


def test_missing_edge_fails_closed(tmp_path):
    path = fixture(tmp_path)
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM edges WHERE destination='rail:DDD'")
    assert find_direct_services(path,'AAA','DDD') == []


def test_validation_and_read_only(tmp_path):
    path = fixture(tmp_path)
    before = path.read_bytes()
    assert find_direct_services(path,'AAA','DDD',limit=1)
    assert path.read_bytes() == before
    with pytest.raises(ValueError):
        find_direct_services(path,'AAA','AAA')
    with pytest.raises(ValueError):
        find_direct_services(path,'AAA','DDD',limit=0)
    with pytest.raises(ValueError):
        find_direct_services(path,'AAA','DDD',max_stops=1)
    assert find_direct_services(path,'AAA','DDD',max_stops=2) == []
