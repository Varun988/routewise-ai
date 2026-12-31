"""Recover railway SQLite from existing, hash-verified research JSON only."""
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from routewise_rail_streaming import stage_sqlite_streaming


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def recover(directory):
    root = Path(directory).resolve()
    if not root.is_dir():
        raise ValueError('Research staging directory missing')
    target = root / 'rail_research_recovered.sqlite'
    if target.exists():
        raise FileExistsError('Recovered database already exists; refusing overwrite')
    report_path = root / 'provenance.json'
    report = json.loads(report_path.read_text(encoding='utf-8'))
    if not isinstance(report, dict) or report.get('status') != 'RESEARCH_ONLY_UNVERIFIED':
        raise ValueError('Expected research-only provenance report')
    files = report.get('files')
    if not isinstance(files, dict):
        raise ValueError('Missing file hashes in provenance')
    for name in ('stations.json', 'trains.json', 'LICENSE'):
        source = root / name
        meta = files.get(name)
        if not source.is_file() or not isinstance(meta, dict):
            raise ValueError('Missing downloaded source or provenance: ' + name)
        expected = meta.get('sha256')
        if not isinstance(expected, str) or len(expected) != 64 or _sha256(source) != expected.lower():
            raise ValueError('SHA-256 mismatch: ' + name)
    # Original 0-byte SQLite is intentionally left in place. The importer runs
    # against temporary links to already-reviewed JSON files, without downloading.
    with tempfile.TemporaryDirectory(prefix='.rail_recovery_', dir=root) as temp:
        working = Path(temp)
        for name in ('stations.json', 'trains.json'):
            (working / name).symlink_to(root / name)
        counts = stage_sqlite_streaming(working)
        staged = working / 'rail_research.sqlite'
        with sqlite3.connect(staged.resolve().as_uri() + '?mode=ro', uri=True) as db:
            integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
            actual = {table: db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]
                      for table in ('stations', 'trains', 'train_stops')}
        if integrity != 'ok' or any(actual[name] != counts[name] for name in actual):
            raise ValueError('Recovered SQLite failed integrity or count checks')
        os.link(staged, target)  # fails rather than overwriting an existing target
    return {'path': str(target), 'counts': counts, 'integrity': 'ok',
            'original_database_preserved': True, 'live_verified': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default='data/external/railway_community')
    args = parser.parse_args()
    print(json.dumps(recover(args.directory), indent=2))


if __name__ == '__main__':
    main()
