import sqlite3
from pathlib import Path
import pytest
from routewise.network_integration import audit_sqlite_graph, GraphAuditError


def sample_db(path):
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE metadata (key TEXT, value TEXT);
    CREATE TABLE terminals (code TEXT, city TEXT, kind TEXT);
    CREATE TABLE services (id TEXT, mode TEXT, origin TEXT, destination TEXT,
        departure TEXT, arrival TEXT, fare INTEGER, status TEXT);
    CREATE TABLE transfers (origin TEXT, destination TEXT, minutes INTEGER, fare INTEGER);
    INSERT INTO metadata VALUES ('snapshot_date', '2027-01-05');
    INSERT INTO terminals VALUES ('SBC', 'BLR', 'RAIL');
    INSERT INTO terminals VALUES ('NZM', 'DEL', 'RAIL');
    INSERT INTO services VALUES ('direct', 'train', 'SBC', 'NZM',
        '2027-01-05T20:00:00', '2027-01-07T05:30:00', 4385, 'WAITLIST');
    """)
    db.commit()
    db.close()


def test_offline_audit_flags_waitlist(tmp_path):
    path = tmp_path / 'graph.sqlite'
    sample_db(path)
    result = audit_sqlite_graph(path)
    assert result.services == 1 and result.waitlisted == 1
    assert result.snapshot_date == '2027-01-05'
    assert result.note.startswith('OFFLINE_ONLY')


def test_bad_schema_fails_closed(tmp_path):
    path = tmp_path / 'bad.sqlite'
    sqlite3.connect(path).close()
    with pytest.raises(GraphAuditError):
        audit_sqlite_graph(path)


def test_missing_database_fails_closed(tmp_path):
    with pytest.raises(GraphAuditError):
        audit_sqlite_graph(tmp_path / 'missing.sqlite')
