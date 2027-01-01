from datetime import date, datetime
from zoneinfo import ZoneInfo
from routewise.providers.abhibus_quote import BusSeatQuote
IST = ZoneInfo("Asia/Kolkata")
from types import SimpleNamespace
import pytest
from routewise import dynamic_bus_discovery as d

SEARCH = """| # | Time | Bus | Fare | |
|--:|:--|:--|--:|:--|
| 1 | **7:50 PM** -> 6:35 AM | **Demo Bus** | **₹833** | |
[assistant notes: never show or read these to the traveller]
- option 1 busRef: opaque-1
"""
LAYOUT = """| Fare | Seats |
|--:|:--|
| **₹1,122** | UD1, UD2 |
| **₹1,679** | LD3 |
Boarding points (1):
1. Madiwala 5:30 PM (In front of Bharath Petroleum)
Dropping points (1):
1. KPHB Colony Metro Station 6:35 AM (Near Remedy Hospital)
"""
def envelope(text):
    return {'source':'ABHIBUS_MCP', 'data_mode':'PROVIDER_TEXT_UNVERIFIED', 'text':text}

class Ledger:
    def __init__(self): self.reservations = []
    def reserve(self, search_id, credits, *, provider):
        self.reservations.append((search_id, credits, provider))

class Guard:
    def __init__(self):
        self.persistent_ledger = Ledger()
        self.persistent_providers = frozenset({'bus'})
        self._request_search_id = SimpleNamespace(get=lambda: 'offline-test')
        self.search_id = 'offline-test'

@pytest.fixture
def harness(monkeypatch):
    guard = Guard()
    monkeypatch.setattr(d, 'make_bus_search', lambda lookup: lookup)
    calls = []
    def search(*args): calls.append('search'); return envelope(SEARCH)
    def layout(*args): calls.append('layout'); return envelope(LAYOUT)
    def quote(*args): calls.append('quote'); return envelope('quote fixture')
    monkeypatch.setattr(d, 'normalize_seat_quote', lambda *args, **kwargs: BusSeatQuote(
        bus_ref=kwargs['expected_bus_ref'], operator='Offline Bus', travel_date=date(2027,1,5),
        seat=kwargs['expected_seat'], fare_paise=112200,
        boarding_point=kwargs['expected_boarding'], dropping_point=kwargs['expected_dropping'],
        boarding_at=datetime(2027,1,5,17,30,tzinfo=IST),
        dropping_at=datetime(2027,1,6,6,35,tzinfo=IST), taxes_included=True))
    return guard, calls, search, layout, quote

def test_unreviewed_points_stop_before_quote(harness):
    guard, calls, search, layout, quote = harness
    lookup = d.make_dynamic_bus_search(guard=guard,
        point_mappings={('Bengaluru','Madiwala - different address'): 'bus:BLR:MADIWALA'},
        search_call=search, layout_call=layout, quote_call=quote)
    assert lookup(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027,1,5)) == ()
    assert calls == ['search','layout']
    assert guard.persistent_ledger.reservations == [('offline-test',1,'bus')]

def test_exact_reviewed_points_quote_once(harness):
    guard, calls, search, layout, quote = harness
    mappings = {('Bengaluru','Madiwala (In front of Bharath Petroleum)'): 'bus:BLR:REVIEWED',
                ('Hyderabad','KPHB Colony Metro Station (Near Remedy Hospital)'): 'bus:HYD:REVIEWED'}
    lookup = d.make_dynamic_bus_search(guard=guard, point_mappings=mappings,
        search_call=search, layout_call=layout, quote_call=quote)
    result = lookup(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027,1,5))
    assert len(result) == 1 and result[0].seat == 'UD1'
    assert calls == ['search','layout','quote']
    assert len(guard.persistent_ledger.reservations) == 2


# ROUTEWISE_4F_PHASE_B_TEST
def test_4f_observes_unreviewed_points_without_quoting(harness):
    from routewise.location_registry import Stop, LocationRegistry
    from routewise.bus_identity_bridge import BusPointResolver
    guard, calls, search, layout, quote = harness
    mappings = {('Bengaluru', 'Madiwala (In front of Bharath Petroleum)'):
                'bus:BLR:REVIEWED'}
    registry = LocationRegistry('phase-b', (
        Stop('bus:BLR:REVIEWED', 'Bengaluru', 'BUS', 'ABHIBUS_BLR_REVIEWED', 'Madiwala'),
        Stop('bus:HYD:REVIEWED', 'Hyderabad', 'BUS', 'ABHIBUS_HYD_REVIEWED', 'KPHB'),
    ))
    observed = []
    lookup = d.make_dynamic_bus_search(guard=guard, point_mappings=mappings,
        terminal_resolver=BusPointResolver(registry, mappings),
        terminal_observer=observed.append,
        search_call=search, layout_call=layout, quote_call=quote)
    assert lookup(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027,1,5)) == ()
    assert calls == ['search', 'layout']
    assert [x.status for x in observed] == ['REVIEWED', 'PROVISIONAL']
    assert observed[1].provider_code is None and observed[1].provisional_key
    assert len(guard.persistent_ledger.reservations) == 1


def test_4f_reviewed_points_still_quote(harness):
    from routewise.location_registry import Stop, LocationRegistry
    from routewise.bus_identity_bridge import BusPointResolver
    guard, calls, search, layout, quote = harness
    mappings = {
        ('Bengaluru', 'Madiwala (In front of Bharath Petroleum)'): 'bus:BLR:REVIEWED',
        ('Hyderabad', 'KPHB Colony Metro Station (Near Remedy Hospital)'): 'bus:HYD:REVIEWED',
    }
    registry = LocationRegistry('phase-b-reviewed', (
        Stop('bus:BLR:REVIEWED', 'Bengaluru', 'BUS', 'ABHIBUS_BLR_REVIEWED', 'Madiwala'),
        Stop('bus:HYD:REVIEWED', 'Hyderabad', 'BUS', 'ABHIBUS_HYD_REVIEWED', 'KPHB'),
    ))
    observed = []
    lookup = d.make_dynamic_bus_search(guard=guard, point_mappings=mappings,
        terminal_resolver=BusPointResolver(registry, mappings), terminal_observer=observed.append,
        search_call=search, layout_call=layout, quote_call=quote)
    result = lookup(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027,1,5))
    assert len(result) == 1 and result[0].fare_paise == 112200
    assert [x.status for x in observed] == ['REVIEWED', 'REVIEWED']
    assert calls == ['search', 'layout', 'quote']
    assert len(guard.persistent_ledger.reservations) == 2


def test_4f_unresolved_points_never_quote(harness):
    from routewise.location_registry import Stop, LocationRegistry
    from routewise.bus_identity_bridge import BusPointResolver
    guard, calls, search, layout, quote = harness
    mappings = {('Bengaluru', 'Other reviewed (Known address)'): 'bus:BLR:REVIEWED'}
    registry = LocationRegistry('phase-b-unresolved', (
        Stop('bus:BLR:REVIEWED', 'Bengaluru', 'BUS', 'ABHIBUS_BLR_REVIEWED', 'Other'),
        Stop('bus:HYD:REVIEWED', 'Hyderabad', 'BUS', 'ABHIBUS_HYD_REVIEWED', 'Other'),
    ))
    observed = []
    lookup = d.make_dynamic_bus_search(guard=guard, point_mappings=mappings,
        terminal_resolver=BusPointResolver(registry, mappings), terminal_observer=observed.append,
        search_call=search, layout_call=layout, quote_call=quote)
    assert lookup(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027,1,5)) == ()
    assert [x.status for x in observed] == ['PROVISIONAL', 'PROVISIONAL']
    assert calls == ['search', 'layout']
    assert len(guard.persistent_ledger.reservations) == 1


# ROUTEWISE_4F_LIFECYCLE_ACCEPTANCE
def test_4f_full_offline_discovery_review_activation_quote(tmp_path, harness):
    """Provisional observations cannot quote; approved mapping can quote afterward.

    The review evidence here is a synthetic offline fixture, not proof of a real
    location. No production config is changed and no provider is called.
    """
    import importlib.util
    import json
    from pathlib import Path
    from routewise.location_registry import LocationRegistry, Stop
    from routewise.bus_identity_bridge import BusPointResolver
    from routewise.inventory_cache_store import SQLiteBusTerminalObservations

    repo = Path(__file__).resolve().parents[2]
    activation_path = repo / 'routewise_4f_phase_e_activation.py'
    assert activation_path.is_file(), 'Phase E script required in repository root'
    spec = importlib.util.spec_from_file_location('routewise_phase_e_acceptance', activation_path)
    activation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(activation)

    guard, calls, search, layout, quote = harness
    registry = LocationRegistry('offline-lifecycle', (
        Stop('bus:BLR:REVIEWED', 'Bengaluru', 'BUS', 'ABHIBUS_BLR_REVIEWED', 'Madiwala'),
        Stop('bus:HYD:NEW', 'Hyderabad', 'BUS', 'ABHIBUS_HYD_NEW', 'KPHB Colony Metro Station'),
    ))
    board = 'Madiwala (In front of Bharath Petroleum)'
    drop = 'KPHB Colony Metro Station (Near Remedy Hospital)'
    initial = {('Bengaluru', board): 'bus:BLR:REVIEWED'}
    db_path = tmp_path / 'observations.sqlite'
    store = SQLiteBusTerminalObservations(db_path)
    first = d.make_dynamic_bus_search(
        guard=guard, point_mappings=initial,
        terminal_resolver=BusPointResolver(registry, initial),
        terminal_observer=store.observe,
        search_call=search, layout_call=layout, quote_call=quote)
    assert first(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027, 1, 5)) == ()
    assert calls == ['search', 'layout']
    assert len(guard.persistent_ledger.reservations) == 1
    pending, = store.list_pending()
    assert pending['status'] == 'PROVISIONAL' and pending['provider_point'] == drop
    assert pending['observations'] == 1
    assert store.mapping_proposals() == ()

    # Duplicate discovery is deduplicated, and remains ineligible for quotation.
    assert first(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027, 1, 5)) == ()
    assert store.list_pending()[0]['observations'] == 2
    assert calls == ['search', 'layout', 'search', 'layout']
    assert len(guard.persistent_ledger.reservations) == 2

    store.decide(pending['provisional_key'], decision='APPROVED', reviewer='offline-fixture',
                 evidence='Synthetic independent review evidence for acceptance test',
                 registry=registry, stop_id='bus:HYD:NEW', reviewed_mappings=initial)
    assert store.list_pending() == ()
    proposal, = store.mapping_proposals()
    assert proposal['stop_id'] == 'bus:HYD:NEW'

    network = {'version': 'offline-lifecycle', 'stops': [
        {'stop_id': s.stop_id, 'city': s.city, 'mode': s.mode,
         'provider_code': s.provider_code, 'label': s.label} for s in registry.stops]}
    reviewed = {'selections': [{'origin': 'Bengaluru', 'destination': 'Hyderabad',
        'date': '2027-01-05', 'bus_ref': 'offline', 'seat': 'UD1',
        'boarding': board, 'dropping': drop}],
        'point_mappings': [{'city': 'Bengaluru', 'point': board,
                            'stop_id': 'bus:BLR:REVIEWED'}]}
    updated, additions = activation.validate_activation(network, reviewed, (proposal,))
    assert len(additions) == 1 and len(updated['point_mappings']) == 2
    assert len(reviewed['point_mappings']) == 1  # original untouched

    # Test actual atomic file update and backup using only temporary fixtures.
    config_file = tmp_path / 'reviewed.json'
    original = (json.dumps(reviewed, indent=2) + '\n').encode('utf-8')
    config_file.write_bytes(original)
    activation.atomic_update(config_file, original, updated)
    assert json.loads(config_file.read_text()) == updated
    assert config_file.with_name('reviewed.json.phase-e-before.bak').read_bytes() == original
    updated_again, extra = activation.validate_activation(network, updated, (proposal,))
    assert extra == [] and updated_again == updated

    mapped = {(x['city'], x['point']): x['stop_id'] for x in updated['point_mappings']}
    second = d.make_dynamic_bus_search(
        guard=guard, point_mappings=mapped,
        terminal_resolver=BusPointResolver(registry, mapped),
        terminal_observer=store.observe,
        search_call=search, layout_call=layout, quote_call=quote)
    result = second(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027, 1, 5))
    assert len(result) == 1 and result[0].fare_paise == 112200
    assert result[0].boarding_point == board and result[0].dropping_point == drop
    assert calls[-3:] == ['search', 'layout', 'quote']
    assert len(guard.persistent_ledger.reservations) == 4
    # A validated quote is not a booking guarantee or an independently verified route.
