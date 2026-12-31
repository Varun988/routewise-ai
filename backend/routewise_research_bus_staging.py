"""Crash-safe incremental GTFS staging; research only, never bookable inventory.

The authoritative feed ledger is in the SAME SQLite transaction as feed rows.
provenance.json is a best-effort derived export, never the import ledger.
"""
import argparse
import json
import os
import sqlite3
from pathlib import Path


def _check_schema(db):
    required = {'bus_stops', 'bus_routes', 'bus_trips', 'bus_stop_times'}
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not required <= tables:
        raise ValueError('Staging database is missing GTFS tables')


def _feed_ids(db):
    return {str(row[0]) for row in db.execute(
        'SELECT feed FROM bus_stops UNION SELECT feed FROM bus_routes '
        'UNION SELECT feed FROM bus_trips UNION SELECT feed FROM bus_stop_times')}


def append_reviewed_feeds(dbpath, reportpath, selected, importer, *, max_mb=30):
    """Import feed descriptors atomically with their evidence. No network in this function.

    importer(db, feed, evidence_dict, max_mb) may download, but is called only
    for a validated, new feed. The caller must review licensing first.
    """
    dbpath, reportpath = Path(dbpath), Path(reportpath)
    if not dbpath.is_file() or not reportpath.is_file():
        raise ValueError('Existing staging database and provenance required')
    if type(max_mb) is not int or not 1 <= max_mb <= 100:
        raise ValueError('Invalid feed size limit')
    if not callable(importer):
        raise ValueError('Importer required')
    report = json.loads(reportpath.read_text(encoding='utf-8'))
    if not isinstance(report, dict) or not isinstance(report.get('sources'), dict):
        raise ValueError('Invalid provenance schema')
    if not isinstance(selected, (list, tuple)):
        raise ValueError('Selected feeds must be a sequence')
    ids = []
    for feed in selected:
        if not isinstance(feed, dict) or not isinstance(feed.get('id'), str):
            raise ValueError('Invalid feed')
        fid = feed['id']
        if not fid or len(fid) > 120 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in fid):
            raise ValueError('Unsafe feed identifier')
        if fid in ids:
            raise ValueError('Duplicate feed identifier')
        ids.append(fid)
    # BEGIN IMMEDIATE ensures concurrent writers cannot race on the import ledger.
    with sqlite3.connect(dbpath, timeout=30) as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            _check_schema(db)
            db.execute('CREATE TABLE IF NOT EXISTS research_feed_imports ('
                       'feed_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, '
                       'evidence_json TEXT NOT NULL, imported_at TEXT NOT NULL)')
            known = {row[0] for row in db.execute('SELECT feed_id FROM research_feed_imports')}
            actual = _feed_ids(db)
            # Legacy imports may exist without a ledger. Never silently import over them.
            if actual - known:
                raise ValueError('Legacy feed rows lack transactional ledger: ' + ','.join(sorted(actual-known)[:10]))
            # A ledger row without feed rows is also suspicious; reject rather than guess.
            if known - actual:
                raise ValueError('Feed ledger contains missing feed rows')
            # Existing JSON may be stale after a crash. SQLite is authoritative.
            imported = {}
            for feed in selected:
                fid = feed['id']
                if fid in known:
                    continue
                evidence = {}
                importer(db, feed, evidence, max_mb)
                if fid not in evidence or not isinstance(evidence[fid], dict):
                    raise ValueError('Importer did not provide feed evidence')
                meta = evidence[fid]
                sha = meta.get('sha256')
                if not isinstance(sha, str) or len(sha) != 64 or any(c not in '0123456789abcdefABCDEF' for c in sha):
                    raise ValueError('Importer evidence missing SHA-256')
                # Reject an apparently successful import with no stored GTFS records.
                count = db.execute('SELECT COUNT(*) FROM bus_trips WHERE feed=?', (fid,)).fetchone()[0]
                if not count:
                    raise ValueError('No bus trips imported for ' + fid)
                timestamp = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
                db.execute('INSERT INTO research_feed_imports VALUES (?,?,?,?)',
                           (fid, sha.lower(), json.dumps(meta, sort_keys=True), timestamp))
                imported[fid] = meta
            db.commit()
        except Exception:
            db.rollback()
            raise
    # Rebuild derived JSON from committed ledger, even after a prior export failure.
    export_provenance(dbpath, reportpath)
    return tuple(imported)


def export_provenance(dbpath, reportpath):
    """Atomic best-effort export; failure never undoes committed feed imports."""
    dbpath, reportpath = Path(dbpath), Path(reportpath)
    report = json.loads(reportpath.read_text(encoding='utf-8'))
    with sqlite3.connect(dbpath) as db:
        rows = db.execute('SELECT feed_id,evidence_json FROM research_feed_imports ORDER BY feed_id').fetchall()
    sources = dict(report.get('sources', {}))
    for fid, text in rows:
        sources[fid] = json.loads(text)
    report['sources'] = sources
    report['feed_import_ledger'] = 'research_feed_imports'
    temp = reportpath.with_name(reportpath.name + '.tmp')
    with temp.open('x', encoding='utf-8') as output:
        output.write(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
        output.flush()
        os.fsync(output.fileno())
    try:
        os.replace(temp, reportpath)
    finally:
        temp.unlink(missing_ok=True)


def main():
    from import_routewise_air_bus import ROOT, catalog, bus_import
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--bus-feed-id', action='append', required=True)
    ap.add_argument('--acknowledge-terms', action='store_true')
    ap.add_argument('--max-feed-mb', type=int, default=30)
    args = ap.parse_args()
    if not args.acknowledge_terms:
        ap.error('Review feed-specific licensing before --acknowledge-terms')
    feeds, _ = catalog()
    by_id = {f.get('id'): f for f in feeds if isinstance(f, dict) and 'bus' in (f.get('modes') or [])}
    selected = []
    for fid in args.bus_feed_id:
        if fid not in by_id:
            ap.error('Unknown bus feed: ' + fid)
        selected.append(by_id[fid])
    result = append_reviewed_feeds(ROOT / 'air_bus_research.sqlite',
                                   ROOT / 'provenance.json', selected, bus_import,
                                   max_mb=args.max_feed_mb)
    print('Imported:', ', '.join(result) if result else 'none (already imported)')
    print('Production routewise_graph.sqlite untouched.')


if __name__ == '__main__':
    main()
