"""Offline directed railway graph compiler tests."""
import sqlite3
import pytest
from routewise_rail_graph_compile import compile_rail_graph
from routewise.research_graph_adapter import ResearchGraph


def fixture(tmp_path):
    source=tmp_path/'source.sqlite'
    with sqlite3.connect(source) as db:
        db.executescript("""CREATE TABLE stations(code TEXT PRIMARY KEY);
            CREATE TABLE trains(number TEXT PRIMARY KEY);
            CREATE TABLE train_stops(train_number TEXT,sequence INTEGER,station_code TEXT);""")
        db.executemany('INSERT INTO stations VALUES (?)',[('SBC',),('BOM',),('NDLS',)])
        db.execute('INSERT INTO trains VALUES (?)',('12345',))
        db.executemany('INSERT INTO train_stops VALUES (?,?,?)',
            [('12345',1,'SBC'),('12345',2,'BOM'),('12345',3,'NDLS')])
    return source


def test_directed_service_graph(tmp_path):
    source=fixture(tmp_path); output=tmp_path/'graph.sqlite'
    result=compile_rail_graph(source,output)
    assert result['nodes']==3 and result['directed_edges']==2
    graph=ResearchGraph(output)
    forward=graph.find('rail:SBC','rail:NDLS',max_hops=3,max_changes=0)
    assert forward and forward[0].service_id=='12345'
    assert graph.find('rail:NDLS','rail:SBC',max_hops=3,max_changes=0)==()
    with pytest.raises(FileExistsError): compile_rail_graph(source,output)


def test_invalid_source_fails_closed(tmp_path):
    source=tmp_path/'empty.sqlite'
    with sqlite3.connect(source): pass
    with pytest.raises(ValueError,match='schema'):
        compile_rail_graph(source,tmp_path/'graph.sqlite')
    assert not (tmp_path/'graph.sqlite').exists()
