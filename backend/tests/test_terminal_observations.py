
"""Phase C: offline SQLite terminal observations, no provider calls."""
from datetime import datetime, timedelta, timezone
import pytest
from routewise.bus_identity_bridge import BusTerminalIdentity
from routewise.inventory_cache_store import SQLiteBusTerminalObservations, InventoryCacheError

KEY = 'abhibus:provisional:' + 'a' * 64

def identity(status='PROVISIONAL', key=KEY):
    return BusTerminalIdentity(status, 'Bengaluru', 'New Point (Near landmark)',
                               provisional_key=key if status == 'PROVISIONAL' else None)

def test_persistent_dedup_and_reopen(tmp_path):
    path = tmp_path / 'observations.sqlite'
    times = iter((datetime(2027, 1, 1, tzinfo=timezone.utc),
                  datetime(2027, 1, 2, tzinfo=timezone.utc)))
    store = SQLiteBusTerminalObservations(path, clock=lambda: next(times))
    assert store.observe(identity()) is True
    assert store.observe(identity()) is True
    row, = SQLiteBusTerminalObservations(path).list_pending()
    assert row['status'] == 'PROVISIONAL' and row['observations'] == 2
    assert row['first_seen'] != row['last_seen']
    assert row['provisional_key'] == KEY

def test_reviewed_and_unresolved_not_persisted(tmp_path):
    store = SQLiteBusTerminalObservations(tmp_path / 'review.sqlite')
    assert store.observe(identity('REVIEWED')) is False
    assert store.observe(identity('UNRESOLVED')) is False
    assert store.list_pending() == ()

def test_bounded_atomic_capacity_and_no_promotion(tmp_path):
    store = SQLiteBusTerminalObservations(tmp_path / 'bounded.sqlite', max_items=1)
    store.observe(identity())
    with pytest.raises(InventoryCacheError, match='capacity'):
        store.observe(identity(key='abhibus:provisional:' + 'b' * 64))
    assert len(store.list_pending()) == 1
    assert set(store.list_pending()[0]) == {
        'provisional_key', 'city', 'provider_point', 'status',
        'first_seen', 'last_seen', 'observations'}

def test_invalid_observation_rejected(tmp_path):
    store = SQLiteBusTerminalObservations(tmp_path / 'invalid.sqlite')
    with pytest.raises(InventoryCacheError):
        store.observe(identity(key='not-a-provisional-key'))
    with pytest.raises(InventoryCacheError):
        store.list_pending(limit=201)
