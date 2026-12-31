'''Offline passenger-stop graph regression tests.'''
import sqlite3
import pytest
from routewise_passenger_stop_graph import dwell_minutes, classify_service, compile_passenger_graph
from routewise.research_graph_adapter import ResearchGraph


def fixture(tmp_path):
    source = tmp_path / 'rail.sqlite'
    with sqlite3.connect(source) as db:
        db.executescript('''
            CREATE TABLE stations(code TEXT PRIMARY KEY);
            CREATE TABLE trains(number TEXT PRIMARY KEY);
            CREATE TABLE train_stops(train_number TEXT,sequence INTEGER,station_code TEXT,
                arrival TEXT,departure TEXT);
        ''')
        db.executemany('INSERT INTO stations VALUES (?)', [('AAA',),('BBB',),('CCC',),('DDD',)])
        db.execute('INSERT INTO trains VALUES (?)', ('12345',))
        db.executemany('INSERT INTO train_stops VALUES (?,?,?,?,?)', [
            ('12345',1,'AAA',None,'10:00:00'),
            ('12345',2,'BBB','10:10:00','10:10:00'),
            ('12345',3,'CCC','10:20:00','10:25:00'),
            ('12345',4,'DDD','11:00:00',None)])
    return source


def test_dwell_classifier_fail_closed():
    assert dwell_minutes('10:20:00','10:25:00') == 5
    assert dwell_minutes('10:20:00','10:20:00') is None
    assert dwell_minutes('23:59:00','00:05:00') is None
    assert dwell_minutes(None,'10:25:00') is None


def test_zero_dwell_excluded_from_passenger_graph(tmp_path):
    source = fixture(tmp_path)
    output = tmp_path / 'passenger.sqlite'
    result = compile_passenger_graph(source,output)
    assert result['potential_stops'] == 1
    assert result['ambiguous_or_pass_through'] == 1
    assert result['directed_edges'] == 2
    graph = ResearchGraph(output)
    assert graph.find('rail:AAA','rail:DDD',max_hops=3,max_changes=0)
    assert not graph.find('rail:AAA','rail:BBB',max_hops=3,max_changes=0)
    assert not graph.find('rail:DDD','rail:AAA',max_hops=3,max_changes=0)
    with sqlite3.connect(output) as db:
        assert db.execute("SELECT classification FROM stop_classifications WHERE station_code='BBB'").fetchone()[0] == 'PASS_THROUGH_OR_AMBIGUOUS'
    with pytest.raises(FileExistsError):
        compile_passenger_graph(source,output)


def test_invalid_source_does_not_publish(tmp_path):
    source = tmp_path / 'empty.sqlite'
    with sqlite3.connect(source):
        pass
    with pytest.raises(ValueError, match='schema'):
        compile_passenger_graph(source,tmp_path/'passenger.sqlite')
    assert not (tmp_path/'passenger.sqlite').exists()
