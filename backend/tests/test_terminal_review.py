
"""Offline controlled terminal reviews; no live provider access."""
import pytest
from routewise.bus_identity_bridge import BusTerminalIdentity
from routewise.inventory_cache_store import SQLiteBusTerminalObservations, InventoryCacheError
from routewise.location_registry import LocationRegistry, Stop

KEY = 'abhibus:provisional:' + 'c' * 64

def setup(tmp_path):
    db = SQLiteBusTerminalObservations(tmp_path / 'review.sqlite')
    db.observe(BusTerminalIdentity('PROVISIONAL', 'Bengaluru',
                                  'New Point (Near landmark)', provisional_key=KEY))
    registry = LocationRegistry('phase-d', (
        Stop('bus:BLR:NEW', 'Bengaluru', 'BUS', 'ABHIBUS_BLR_NEW', 'New Point'),
        Stop('bus:HYD:OTHER', 'Hyderabad', 'BUS', 'ABHIBUS_HYD_OTHER', 'Other'),
    ))
    return db, registry

def test_approve_existing_stop_without_automatic_mapping(tmp_path):
    db, registry = setup(tmp_path)
    mappings = {}
    assert db.decide(KEY, decision='APPROVED', reviewer='human-reviewer',
                     evidence='Verified exact boarding location independently',
                     registry=registry, stop_id='bus:BLR:NEW', reviewed_mappings=mappings)
    assert mappings == {} and db.list_pending() == ()
    assert db.mapping_proposals() == ({'city': 'Bengaluru',
        'point': 'New Point (Near landmark)', 'stop_id': 'bus:BLR:NEW',
        'provisional_key': KEY},)
    with pytest.raises(InventoryCacheError, match='already decided'):
        db.decide(KEY, decision='APPROVED', reviewer='human-reviewer',
                  evidence='Verified exact boarding location independently',
                  registry=registry, stop_id='bus:BLR:NEW', reviewed_mappings={})

def test_reject_is_audited_without_proposal(tmp_path):
    db, _ = setup(tmp_path)
    db.decide(KEY, decision='REJECTED', reviewer='reviewer',
              evidence='Provider point cannot be independently verified')
    assert db.list_pending() == () and db.mapping_proposals() == ()
    assert db.list_decisions()[0]['decision'] == 'REJECTED'

def test_wrong_city_and_duplicate_stop_rejected(tmp_path):
    db, registry = setup(tmp_path)
    with pytest.raises(InventoryCacheError, match='same city'):
        db.decide(KEY, decision='APPROVED', reviewer='reviewer',
                  evidence='Verified exact boarding location independently',
                  registry=registry, stop_id='bus:HYD:OTHER', reviewed_mappings={})
    with pytest.raises(InventoryCacheError, match='already assigned'):
        db.decide(KEY, decision='APPROVED', reviewer='reviewer',
                  evidence='Verified exact boarding location independently',
                  registry=registry, stop_id='bus:BLR:NEW',
                  reviewed_mappings={('Bengaluru','Different (Address)'): 'bus:BLR:NEW'})
    assert len(db.list_pending()) == 1

def test_review_requires_evidence(tmp_path):
    db, registry = setup(tmp_path)
    with pytest.raises(InventoryCacheError, match='evidence'):
        db.decide(KEY, decision='APPROVED', reviewer='reviewer', evidence='yes',
                  registry=registry, stop_id='bus:BLR:NEW', reviewed_mappings={})
