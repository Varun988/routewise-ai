"""Offline streaming railway import regression tests."""
import json
import sqlite3
import pytest
from routewise_rail_streaming import iter_json_array, stage_sqlite_streaming


def fixture(tmp_path, *, invalid=False):
    stations = [{'code':'SBC','name':'Bengaluru','state':'Karnataka','coordinates':{'latitude':12.9,'longitude':77.6}},
                {'code':'NDLS','name':'New Delhi','state':'Delhi','coordinates':{'latitude':28.6,'longitude':77.2}}]
    route = [{'sequence':1,'stationCode':'SBC','arrivalTime':None,'departureTime':'10:00:00','journeyDay':1},
             {'sequence':2 if not invalid else 1,'stationCode':'NDLS','arrivalTime':'09:00:00','departureTime':None,'journeyDay':2}]
    trains = [{'trainNumber':'12345','trainName':'Fixture Express','runningDays':{'MON':True},'completeOrderedRoute':route}]
    (tmp_path/'stations.json').write_text(json.dumps(stations))
    (tmp_path/'trains.json').write_text(json.dumps(trains))


def test_streams_array_across_small_chunks(tmp_path):
    p = tmp_path/'list.json'
    data = [{'x':'a'*5000}, {'y':3}, {'z':[1,2]}]
    p.write_text(json.dumps(data))
    assert list(iter_json_array(p, chunk_chars=1024)) == data


def test_rejects_malformed_and_trailing_data(tmp_path):
    p = tmp_path/'bad.json'
    p.write_text('[{"a":1},]')
    with pytest.raises(ValueError): list(iter_json_array(p, chunk_chars=1024))
    p.write_text('[1] false')
    with pytest.raises(ValueError): list(iter_json_array(p, chunk_chars=1024))


def test_streaming_import_and_direction(tmp_path):
    fixture(tmp_path)
    counts = stage_sqlite_streaming(tmp_path)
    assert counts == {'stations':2,'trains':1,'train_stops':2,'rejected_trains':0}
    with sqlite3.connect(tmp_path/'rail_research.sqlite') as db:
        assert db.execute('SELECT station_code FROM train_stops ORDER BY sequence').fetchall() == [('SBC',),('NDLS',)]
    with pytest.raises(RuntimeError): stage_sqlite_streaming(tmp_path)


def test_invalid_sequence_does_not_publish(tmp_path):
    fixture(tmp_path, invalid=True)
    with pytest.raises(ValueError, match='No valid railway services'):
        stage_sqlite_streaming(tmp_path)
    assert not (tmp_path/'rail_research.sqlite').exists()
    assert not (tmp_path/'rail_research.sqlite.tmp').exists()


def test_missing_station_rejected(tmp_path):
    fixture(tmp_path)
    p = tmp_path/'trains.json'
    obj = json.loads(p.read_text())
    obj[0]['completeOrderedRoute'][1]['stationCode'] = 'UNKNOWN'
    p.write_text(json.dumps(obj))
    with pytest.raises(ValueError, match='No valid railway services'):
        stage_sqlite_streaming(tmp_path)
