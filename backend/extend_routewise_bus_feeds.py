#!/usr/bin/env python3
"""Append selected GTFS bus feeds to existing RouteWise research SQLite safely.
Usage: python extend_routewise_bus_feeds.py --bus-feed-id apsrtc --acknowledge-terms
"""
import argparse
import json
import os
import sqlite3
from pathlib import Path
from import_routewise_air_bus import ROOT, catalog, bus_import


def extend(ids, max_mb=30):
    dbpath = ROOT / 'air_bus_research.sqlite'
    reportpath = ROOT / 'provenance.json'
    if not dbpath.is_file() or not reportpath.is_file():
        raise RuntimeError('Existing staging DB and provenance.json required')
    report = json.loads(reportpath.read_text())
    feeds, catalog_meta = catalog()
    by_id = {f.get('id'): f for f in feeds if 'bus' in (f.get('modes') or [])}
    chosen = []
    for fid in ids:
        if fid not in by_id:
            raise ValueError(f'Unknown bus feed: {fid}')
        if fid in report.get('sources', {}):
            print('Already imported, skipping:', fid)
            continue
        chosen.append(by_id[fid])
    if not chosen:
        print('Nothing new to import')
        return
    db = sqlite3.connect(dbpath)
    try:
        db.execute('BEGIN IMMEDIATE')
        new_evidence = {}
        for feed in chosen:
            print('Importing:', feed['id'], flush=True)
            bus_import(db, feed, new_evidence, max_mb)
        # Write metadata before committing data. On failure, database is rolled back.
        updated = dict(report)
        updated['sources'] = dict(report.get('sources', {}), **new_evidence)
        updated['catalog'] = catalog_meta
        tmp = reportpath.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(updated, indent=2) + '\n')
        db.commit()
        os.replace(tmp, reportpath)
        print('Added:', ', '.join(new_evidence))
        print('Production routewise_graph.sqlite NOT modified')
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--bus-feed-id', action='append', required=True)
    ap.add_argument('--acknowledge-terms', action='store_true')
    ap.add_argument('--max-feed-mb', type=int, default=30)
    args = ap.parse_args()
    if not args.acknowledge_terms:
        ap.error('Review each feed source licence and pass --acknowledge-terms')
    if not 1 <= args.max_feed_mb <= 100:
        ap.error('Max feed MB must be 1..100')
    extend(args.bus_feed_id, args.max_feed_mb)

if __name__ == '__main__':
    main()
