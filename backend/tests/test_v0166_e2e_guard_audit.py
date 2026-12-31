"""v0.16.6 audit regression tests: no live provider calls."""
from datetime import date
from types import SimpleNamespace
import sqlite3
from routewise.e2e_guard_audit import summarize_plan, audit_rail_ledger


def test_query_plan_audit_reports_three_modes_without_calls():
    day = date(2027, 1, 5)
    queries = [SimpleNamespace(mode=m, origin=a, destination=b, journey_date=day)
               for m,a,b in [('TRAIN','A','B'),('BUS','B','C'),('FLIGHT','C','D')]]
    plan = SimpleNamespace(queries=queries, truncated=False)
    result = summarize_plan(plan)
    assert result['modes'] == ['BUS', 'FLIGHT', 'TRAIN']
    assert result['query_count'] == 3
    assert result['deduplicated']
    assert result['provider_calls_made_by_audit'] == 0
    plan.queries = queries + [queries[0]]
    assert not summarize_plan(plan)['deduplicated']


def test_rail_audit_preserves_reservations(tmp_path):
    dbfile = tmp_path / 'ledger.sqlite'
    with sqlite3.connect(dbfile) as db:
        db.execute('CREATE TABLE reservations (search_id TEXT, provider TEXT, credits INTEGER, day TEXT, month TEXT)')
        db.executemany('INSERT INTO reservations VALUES (?,?,?,?,?)',
                       [('a','train',1,'2026-12-31','2026-12'),
                        ('a','train',1,'2026-12-31','2026-12'),
                        ('b','train',1,'2026-12-31','2026-12')])
    report = audit_rail_ledger(dbfile, day='2026-12-31', limit=2)
    assert report['daily_calls'] == 3
    assert report['daily_distinct_search_ids'] == 2
    assert report['daily_budget_exhausted']
    with sqlite3.connect(dbfile) as db:
        assert db.execute('SELECT COUNT(*) FROM reservations').fetchone()[0] == 3
