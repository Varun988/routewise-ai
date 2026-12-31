"""Offline transactional import regression tests."""
import json
import sqlite3
from pathlib import Path
import pytest
from routewise_research_bus_staging import append_reviewed_feeds, export_provenance


def setup(tmp_path):
    dbpath = tmp_path / 'research.sqlite'
    reportpath = tmp_path / 'provenance.json'
    with sqlite3.connect(dbpath) as db:
        db.executescript("""CREATE TABLE bus_stops(feed TEXT, stop_id TEXT);
        CREATE TABLE bus_routes(feed TEXT, route_id TEXT);
        CREATE TABLE bus_trips(feed TEXT, trip_id TEXT);
        CREATE TABLE bus_stop_times(feed TEXT, trip_id TEXT);""")
    reportpath.write_text(json.dumps({'sources': {}, 'status': 'RESEARCH_ONLY_NOT_LIVE'}))
    return dbpath, reportpath


def importer(db, feed, evidence, max_mb):
    db.execute('INSERT INTO bus_trips VALUES (?,?)', (feed['id'], 'trip-1'))
    evidence[feed['id']] = {'sha256': 'a' * 64, 'status': 'STATIC_UNVERIFIED'}


def test_import_is_atomic_and_idempotent(tmp_path):
    dbpath, reportpath = setup(tmp_path)
    feed = {'id': 'feed_1'}
    assert append_reviewed_feeds(dbpath, reportpath, [feed], importer) == ('feed_1',)
    assert append_reviewed_feeds(dbpath, reportpath, [feed], importer) == ()
    with sqlite3.connect(dbpath) as db:
        assert db.execute('SELECT COUNT(*) FROM bus_trips').fetchone()[0] == 1
        assert db.execute('SELECT COUNT(*) FROM research_feed_imports').fetchone()[0] == 1
    assert 'feed_1' in json.loads(reportpath.read_text())['sources']


def test_failure_rolls_back_feed_and_ledger(tmp_path):
    dbpath, reportpath = setup(tmp_path)
    def broken(db, feed, evidence, max_mb):
        db.execute('INSERT INTO bus_trips VALUES (?,?)', (feed['id'], 'trip-1'))
        raise RuntimeError('interrupted import')
    with pytest.raises(RuntimeError):
        append_reviewed_feeds(dbpath, reportpath, [{'id': 'feed_1'}], broken)
    with sqlite3.connect(dbpath) as db:
        assert db.execute('SELECT COUNT(*) FROM bus_trips').fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='research_feed_imports'").fetchone()[0] == 0


def test_provenance_can_be_repaired_from_ledger(tmp_path):
    dbpath, reportpath = setup(tmp_path)
    append_reviewed_feeds(dbpath, reportpath, [{'id': 'feed_1'}], importer)
    reportpath.write_text(json.dumps({'sources': {}}))
    export_provenance(dbpath, reportpath)
    assert 'feed_1' in json.loads(reportpath.read_text())['sources']


def test_legacy_rows_fail_closed(tmp_path):
    dbpath, reportpath = setup(tmp_path)
    with sqlite3.connect(dbpath) as db:
        db.execute('INSERT INTO bus_trips VALUES (?,?)', ('old', 'trip'))
    with pytest.raises(ValueError, match='Legacy feed'):
        append_reviewed_feeds(dbpath, reportpath, [{'id': 'new'}], importer)
