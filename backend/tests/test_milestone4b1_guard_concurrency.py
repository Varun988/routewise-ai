from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier, Lock
from time import sleep
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_query_planner import ProviderQuery


def query(day=5, tentative=False):
    return ProviderQuery('BUS', 'AAA', 'BBB', date(2027, 1, day), tentative)


def test_simultaneous_identical_requests_execute_once():
    guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20)}, enabled=True)
    start = Barrier(8)
    calls = []
    lock = Lock()
    def executor(q):
        with lock:
            calls.append(q)
        sleep(0.025)
        return ('normalized',)
    def worker(_):
        start.wait(timeout=5)
        return guard.run('bus', query(), executor)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(8)))
    assert len(calls) == 1
    assert sum(not r.from_cache for r in results) == 1
    assert all(r.value == ('normalized',) for r in results)
    assert guard.total['bus'] == 1


def test_different_dates_do_not_share_cache():
    guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20)}, enabled=True)
    calls = []
    def execute(q):
        calls.append(q)
        return q.journey_date
    assert not guard.run('bus', query(5), execute).from_cache
    assert not guard.run('bus', query(6), execute).from_cache
    assert guard.run('bus', query(5), execute).from_cache
    assert len(calls) == 2


def test_tentative_metadata_does_not_duplicate_provider_call():
    guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=20)}, enabled=True)
    calls = []
    def execute(q):
        calls.append(q)
        return ('result',)
    assert not guard.run('bus', query(tentative=False), execute).from_cache
    assert guard.run('bus', query(tentative=True), execute).from_cache
    assert len(calls) == 1
