"""Safe, offline RouteWise persistent-budget readiness and initialization.

No provider calls, no live flags changed. Uses the existing ledger implementation.
"""
import argparse
import json
import os
import sqlite3
import tempfile
from pathlib import Path

DEFAULT_LEDGER = 'data/external/multimodal_research/v2_provider_ledger.sqlite'


def initialize_ledger(path, *, ledger_factory=None):
    path = Path(path).expanduser().resolve()
    if path.exists():
        raise FileExistsError('Existing ledger preserved; choose a new path')
    if not path.parent.is_dir():
        raise ValueError('Ledger parent directory must already exist')
    if ledger_factory is None:
        from routewise.providers.persistent_budget import PersistentCreditLedger
        ledger_factory = PersistentCreditLedger
    fd, temporary = tempfile.mkstemp(prefix='.routewise-ledger-', suffix='.sqlite', dir=path.parent)
    os.close(fd)
    temp = Path(temporary)
    try:
        ledger = ledger_factory(str(temp), max_calls_per_search=12,
            max_credits_per_search=12, max_calls_daily=60,
            max_credits_daily=60, max_calls_monthly=600,
            max_credits_monthly=600)
        # A read-only snapshot exercises the real ledger API without consuming credits.
        ledger.snapshot('routewise-readiness-check', provider='kiwi')
        with sqlite3.connect(temp.as_uri() + '?mode=ro', uri=True) as db:
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Ledger integrity check failed')
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            if not tables:
                raise ValueError('Ledger schema was not initialized')
        os.link(temp, path)  # atomic no-overwrite publication
    finally:
        temp.unlink(missing_ok=True)
    return {'ledger':str(path),'integrity':'ok', 'credits_reserved':0,
            'live_providers_enabled':False,'live_requests':0}


def readiness():
    names = ('ROUTEWISE_V2_CONFIG_PATH','ROUTEWISE_PROVIDER_LEDGER_DB',
             'ROUTEWISE_REVIEWED_BUS_CONFIG','ROUTEWISE_RAIL_API_KEY')
    flags = ('ROUTEWISE_LIVE_RAIL_ENABLED','ROUTEWISE_LIVE_FLIGHT_ENABLED','ROUTEWISE_ENABLE_KIWI')
    return {'configured':{name:bool(os.getenv(name)) for name in names},
            'enabled':{name:os.getenv(name)=='1' for name in flags},
            'note':'Configuration inspection only; no providers contacted'}


def main():
    p=argparse.ArgumentParser(description='Offline guarded live provider readiness')
    p.add_argument('--initialize-ledger', action='store_true')
    p.add_argument('--path',default=DEFAULT_LEDGER)
    args=p.parse_args()
    if args.initialize_ledger:
        print(json.dumps(initialize_ledger(args.path),indent=2))
    else:
        print(json.dumps(readiness(),indent=2))
        print('Use --initialize-ledger to explicitly create a NEW persistent budget database.')

if __name__=='__main__':
    main()
