import sqlite3
from routewise.research_graph_adapter import ResearchGraph


def test_service_aware_discovery(tmp_path):
    p = tmp_path / 'research.sqlite'
    with sqlite3.connect(p) as db:
        db.execute('CREATE TABLE nodes(id TEXT, mode TEXT)')
        db.execute('CREATE TABLE edges(mode TEXT, origin TEXT, destination TEXT, service_id TEXT, status TEXT)')
        db.executemany('INSERT INTO nodes VALUES (?,?)',
                       [(f'rail:{x}', 'TRAIN') for x in ('A', 'B', 'C', 'D')])
        db.executemany('INSERT INTO edges VALUES (?,?,?,?,?)', [
            ('TRAIN','rail:A','rail:B','10001','STATIC_UNVERIFIED'),
            ('TRAIN','rail:B','rail:C','10001','STATIC_UNVERIFIED'),
            ('TRAIN','rail:C','rail:D','10002','STATIC_UNVERIFIED')])
    graph = ResearchGraph(p)
    direct = graph.find('rail:A','rail:C',max_changes=0)
    assert len(direct) == 1 and direct[0].service_ids == ('10001',)
    assert direct[0].bookable is False
    assert graph.find('rail:A','rail:D',max_changes=0) == ()
    connecting = graph.find('rail:A','rail:D',max_changes=1)
    assert len(connecting) == 1
    assert connecting[0].interchange_stops == ('rail:C',)
