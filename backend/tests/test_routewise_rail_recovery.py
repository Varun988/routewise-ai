"""Offline, non-destructive recovery tests."""
import hashlib
import json
import sqlite3
import pytest
from routewise_rail_recovery import recover


def make_fixture(root):
    station = [{'code':'SBC','name':'Bengaluru','state':'Karnataka'},
               {'code':'NDLS','name':'New Delhi','state':'Delhi'}]
    trains = [{'trainNumber':'12345','trainName':'Fixture Express','runningDays':{'MON':True},
               'completeOrderedRoute':[
                 {'sequence':1,'stationCode':'SBC','departureTime':'10:00:00','journeyDay':1},
                 {'sequence':2,'stationCode':'NDLS','arrivalTime':'09:00:00','journeyDay':2}]}]
    (root/'stations.json').write_text(json.dumps(station))
    (root/'trains.json').write_text(json.dumps(trains))
    (root/'LICENSE').write_text('fixture license')
    files = {}
    for name in ('stations.json','trains.json','LICENSE'):
        raw = (root/name).read_bytes()
        files[name] = {'sha256':hashlib.sha256(raw).hexdigest(), 'bytes':len(raw)}
    (root/'provenance.json').write_text(json.dumps({'status':'RESEARCH_ONLY_UNVERIFIED','files':files}))
    (root/'rail_research.sqlite').touch()


def test_recovers_without_touching_original(tmp_path):
    make_fixture(tmp_path)
    result = recover(tmp_path)
    assert result['counts']['trains'] == 1
    assert (tmp_path/'rail_research.sqlite').stat().st_size == 0
    with sqlite3.connect(tmp_path/'rail_research_recovered.sqlite') as db:
        assert db.execute('SELECT COUNT(*) FROM train_stops').fetchone()[0] == 2
    with pytest.raises(FileExistsError): recover(tmp_path)


def test_hash_mismatch_blocks_recovery(tmp_path):
    make_fixture(tmp_path)
    (tmp_path/'trains.json').write_text('[]')
    with pytest.raises(ValueError, match='SHA-256'):
        recover(tmp_path)
    assert not (tmp_path/'rail_research_recovered.sqlite').exists()


def test_missing_provenance_blocks_recovery(tmp_path):
    make_fixture(tmp_path)
    (tmp_path/'provenance.json').write_text('{}')
    with pytest.raises(ValueError, match='research-only'):
        recover(tmp_path)
