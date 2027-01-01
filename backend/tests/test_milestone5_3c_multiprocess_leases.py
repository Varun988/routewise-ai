"""Separate-process tests of SQLite query leases. All provider output is synthetic."""
import multiprocessing as mp
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from routewise.inventory_cache_store import SQLiteInventoryCache
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_query_planner import ProviderQuery
from routewise.providers.persistent_budget import PersistentCreditLedger
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode


def query():
    return ProviderQuery('BUS', 'AAA', 'BBB', date(2027, 1, 20), False)


def preview(at=None):
    now = (at or datetime.now(timezone.utc)) - timedelta(seconds=1)
    dep = datetime(2027, 1, 20, 8, tzinfo=timezone.utc)
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B-1', 'STA', 'STB',
                         dep, dep + timedelta(hours=8), 100000, now,
                         availability_status='UNCONFIRMED')


def _guard_worker(db_path, ledger_path, ready, go, results):
    try:
        store = SQLiteInventoryCache(db_path)
        guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20)},
                              enabled=True, inventory_cache=store)
        ledger = PersistentCreditLedger(ledger_path)
        ready.put('ready')
        if not go.wait(timeout=8):
            raise RuntimeError('start timed out')
        def execute(q):
            ledger.reserve('shared-search', 1, provider='bus')
            sleep(0.35)
            return (preview(),)
        outcome = guard.run('bus', query(), execute)
        results.put(('ok', outcome.from_cache, len(outcome.value)))
    except BaseException as exc:
        results.put(('error', type(exc).__name__, str(exc)))


def _crash_owner(db_path, ready):
    store = SQLiteInventoryCache(db_path)
    assert store.try_claim('bus', query(), 'crashed-owner', lease_seconds=120)
    ready.put('claimed')
    ready.close()
    ready.join_thread()
    os._exit(17)


def _replacement_owner(db_path, fake_now, results):
    store = SQLiteInventoryCache(db_path, clock=lambda: fake_now)
    won = store.try_claim('bus', query(), 'replacement', lease_seconds=120)
    saved = store.put('bus', query(), (preview(fake_now),), claim_owner='replacement') if won else False
    results.put((won, saved))


def _join(proc):
    proc.join(timeout=12)
    if proc.is_alive():
        proc.terminate()
        proc.join(timeout=5)
        raise AssertionError('Child process hung')


def test_distinct_processes_share_one_execution_and_one_credit():
    with TemporaryDirectory() as tmp:
        ctx = mp.get_context('spawn')
        db = str(Path(tmp) / 'inventory.sqlite')
        ledger = str(Path(tmp) / 'credits.sqlite')
        ready, results, go = ctx.Queue(), ctx.Queue(), ctx.Event()
        workers = [ctx.Process(target=_guard_worker, args=(db, ledger, ready, go, results))
                   for _ in range(2)]
        for proc in workers:
            proc.start()
        try:
            assert [ready.get(timeout=8) for _ in workers] == ['ready', 'ready']
            go.set()
            outcomes = [results.get(timeout=9) for _ in workers]
            for proc in workers:
                _join(proc)
                assert proc.exitcode == 0
            assert sorted(outcomes) == [('ok', False, 1), ('ok', True, 1)], outcomes
            with sqlite3.connect(ledger) as conn:
                assert conn.execute('SELECT COUNT(*),SUM(credits) FROM reservations').fetchone() == (1, 1)
        finally:
            go.set()
            for proc in workers:
                if proc.is_alive():
                    proc.terminate()
                    proc.join(timeout=5)


def test_crashed_process_claim_is_recoverable_after_expiry():
    with TemporaryDirectory() as tmp:
        ctx = mp.get_context('spawn')
        db = str(Path(tmp) / 'inventory.sqlite')
        ready = ctx.Queue()
        proc = ctx.Process(target=_crash_owner, args=(db, ready))
        proc.start()
        try:
            assert ready.get(timeout=8) == 'claimed'
            _join(proc)
            assert proc.exitcode == 17
            store = SQLiteInventoryCache(db)
            assert not store.try_claim('bus', query(), 'new-owner', lease_seconds=120)
            # Advance the injected clock; do not sleep for 120 seconds.
            future = datetime.now(timezone.utc) + timedelta(seconds=121)
            later = SQLiteInventoryCache(db, clock=lambda: future)
            assert later.try_claim('bus', query(), 'new-owner', lease_seconds=120)
        finally:
            if proc.is_alive():
                proc.terminate()
                proc.join(timeout=5)


def test_replacement_process_fences_expired_owner_write():
    with TemporaryDirectory() as tmp:
        ctx = mp.get_context('spawn')
        db = str(Path(tmp) / 'inventory.sqlite')
        original = SQLiteInventoryCache(db)
        assert original.try_claim('bus', query(), 'original', lease_seconds=120)
        future = datetime.now(timezone.utc) + timedelta(seconds=121)
        results = ctx.Queue()
        proc = ctx.Process(target=_replacement_owner, args=(db, future, results))
        proc.start()
        try:
            assert results.get(timeout=8) == (True, True)
            _join(proc)
            assert proc.exitcode == 0
            later = SQLiteInventoryCache(db, clock=lambda: future)
            assert later.put('bus', query(), (preview(future),), claim_owner='original') is False
            assert len(later.get('bus', query())) == 1
        finally:
            if proc.is_alive():
                proc.terminate()
                proc.join(timeout=5)


def test_fixed_lease_does_not_guarantee_exactly_once_execution():
    # A slow executor can continue after lease expiry. This documents the
    # limitation instead of incorrectly asserting that duplicates are impossible.
    with TemporaryDirectory() as tmp:
        db = str(Path(tmp) / 'inventory.sqlite')
        first = SQLiteInventoryCache(db)
        assert first.try_claim('bus', query(), 'still-executing', lease_seconds=120)
        future = datetime.now(timezone.utc) + timedelta(seconds=121)
        second = SQLiteInventoryCache(db, clock=lambda: future)
        assert second.try_claim('bus', query(), 'new-executor', lease_seconds=120)
        assert second.put('bus', query(), (preview(future),), claim_owner='new-executor')
        assert second.put('bus', query(), (preview(future),), claim_owner='still-executing') is False
