'''Offline tests for railway quality diagnostics.'''
import sqlite3
from routewise_rail_quality import audit_route, audit_services


def fixture(tmp_path):
    source=tmp_path/'source.sqlite'
    graph=tmp_path/'graph.sqlite'
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE train_stops(train_number TEXT,sequence INTEGER,station_code TEXT,arrival TEXT,departure TEXT);''')
        db.executemany('INSERT INTO train_stops VALUES (?,?,?,?,?)',[
            ('1',1,'AAA',None,'08:00:00'),('1',2,'MID','09:00:00','09:00:00'),('1',3,'DDD','10:00:00',None),
            ('2',1,'AAA',None,'08:00:00'),('2',2,'DDD','10:00:00',None)])
    with sqlite3.connect(graph) as db:
        db.executescript('''CREATE TABLE stop_classifications(train_number TEXT,sequence INTEGER,station_code TEXT,classification TEXT);
            CREATE TABLE edges(origin TEXT,destination TEXT,service_id TEXT,mode TEXT,status TEXT);''')
        db.executemany('INSERT INTO stop_classifications VALUES (?,?,?,?)',[
            ('1',1,'AAA','ORIGIN_UNVERIFIED'),('1',2,'MID','PASS_THROUGH_OR_AMBIGUOUS'),('1',3,'DDD','DESTINATION_UNVERIFIED'),
            ('2',1,'AAA','AMBIGUOUS'),('2',2,'DDD','DESTINATION_UNVERIFIED')])
        db.execute("INSERT INTO edges VALUES ('rail:AAA','rail:DDD','1','TRAIN','STATIC_UNVERIFIED')")
    return source,graph


def test_diagnoses_and_coverage(tmp_path):
    s,g=fixture(tmp_path)
    assert audit_route(s,g,'1','AAA','DDD')['diagnosis']=='PATH_PRESENT'
    assert audit_route(s,g,'2','AAA','DDD')['diagnosis']=='BOARDING_OR_ALIGHTING_CLASSIFICATION_REJECTED'
    assert audit_route(s,g,'1','DDD','AAA')['diagnosis']=='NO_ORDERED_SOURCE_PAIR'
    result=audit_services(s,g)
    assert result['categories']['HAS_PASSENGER_EDGES']==1
    assert result['categories']['CLASSIFIED_WITHOUT_PASSENGER_EDGES']==1


def test_missing_edge(tmp_path):
    s,g=fixture(tmp_path)
    with sqlite3.connect(g) as db: db.execute('DELETE FROM edges')
    assert audit_route(s,g,'1','AAA','DDD')['diagnosis']=='INCOMPLETE_GRAPH_PATH'
