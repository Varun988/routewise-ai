"""Offline AbhiBus Markdown -> validated quote -> exact V2 route acceptance."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from routewise import dynamic_bus_discovery as d
from routewise.api.v2 import V2Config, router
from routewise.bus_v2_binding import with_validated_bus_search
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import Stop, LocationRegistry
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.providers.abhibus_quote import BusSeatQuote
from routewise.providers.persistent_budget import PersistentCreditLedger

IST = ZoneInfo('Asia/Kolkata')
D = date(2027, 1, 20)
BOARD = 'Paldi (Opposite Paldi bus stand)'
DROP = 'Borivali (Near Borivali station)'
MAPPINGS = {('Ahmedabad', BOARD): 'bus:AMD:PALDI',
            ('Mumbai', DROP): 'bus:BOM:BORIVALI'}
SEARCH = """| # | Time | Bus | Fare | |
|--:|:--|:--|--:|:--|
| 1 | **10:00 AM** -> 5:00 PM | **Offline Bus** | **₹1,000** | |
[assistant notes: never show or read these to the traveller]
- option 1 busRef: offline-ref
"""
LAYOUT = """| Fare | Seats |
|--:|:--|
| **₹1,200** | LD1 |
| **₹1,000** | UD1 |
Boarding points (1):
1. Paldi 10:00 AM (Opposite Paldi bus stand)
Dropping points (1):
1. Borivali 5:00 PM (Near Borivali station)
"""
def envelope(text):
    return {'source': 'ABHIBUS_MCP', 'data_mode': 'PROVIDER_TEXT_UNVERIFIED', 'text': text}

@pytest.fixture
def setup(monkeypatch, tmp_path):
    # ProviderGuard intentionally requires the real persistent ledger type.
    # Use an isolated SQLite file; no production ledger or network is touched.
    ledger = PersistentCreditLedger(
        tmp_path / 'v2_acceptance_ledger.sqlite',
        max_calls_per_search=12, max_credits_per_search=12,
        max_calls_daily=60, max_credits_daily=60,
        max_calls_monthly=600, max_credits_monthly=600)
    reservations = []
    original_reserve = PersistentCreditLedger.reserve
    def traced_reserve(self, *args, **kwargs):
        result = original_reserve(self, *args, **kwargs)
        reservations.append((args, kwargs))
        return result
    monkeypatch.setattr(PersistentCreditLedger, 'reserve', traced_reserve)
    guard = ProviderGuard({'bus': GuardPolicy(max_calls_per_window=3, max_calls_per_session=6)},
                          enabled=True, persistent_ledger=ledger,
                          search_id='offline-4e-v2', persistent_providers=frozenset({'bus'}))
    registry = LocationRegistry('v1', [
        Stop('bus:AMD:PALDI', 'Ahmedabad', 'BUS', 'AMD_PALDI', 'Paldi'),
        Stop('bus:BOM:BORIVALI', 'Mumbai', 'BUS', 'BOM_BORIVALI', 'Borivali')])
    cfg = V2Config((NetworkEdge('Ahmedabad', 'Mumbai', 'BUS', 100000, 420),), registry, guard)
    operations = []
    def search(*args): operations.append('search'); return envelope(SEARCH)
    def layout(*args): operations.append('layout'); return envelope(LAYOUT)
    def quote(*args): operations.append('quote'); return envelope('offline quote')
    def normalize(response, **kwargs):
        assert kwargs['expected_seat'] == 'UD1'
        return BusSeatQuote(kwargs['expected_bus_ref'], 'Offline Bus', D, 'UD1', 100000,
                            kwargs['expected_boarding'], kwargs['expected_dropping'],
                            datetime(2027,1,20,10,tzinfo=IST), datetime(2027,1,20,17,tzinfo=IST), True)
    monkeypatch.setattr(d, 'normalize_seat_quote', normalize)
    return cfg, guard, reservations, operations, search, layout, quote

def request(cfg):
    app = FastAPI()
    app.include_router(router)
    app.state.routewise_v2 = cfg
    return TestClient(app).post('/api/v1/search-v2', json={
        'origin':'Ahmedabad', 'destination':'Mumbai', 'departure_date':D.isoformat()})

def test_reviewed_markdown_quote_reaches_v2(setup):
    cfg, guard, ledger, ops, search, layout, quote = setup
    dynamic = d.make_dynamic_bus_search(guard=guard, point_mappings=MAPPINGS,
                                        search_call=search, layout_call=layout, quote_call=quote)
    response = request(with_validated_bus_search(cfg, dynamic, MAPPINGS))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['returned_count'] == 1, payload
    leg = payload['routes'][0]['legs'][0]
    assert (leg['origin_stop'], leg['destination_stop']) == ('bus:AMD:PALDI', 'bus:BOM:BORIVALI')
    assert payload['booking_guaranteed'] is False
    assert ops == ['search','layout','quote']
    assert len(ledger) >= 3  # layout and quote; guard reserves initial search

def test_unreviewed_point_cannot_create_v2_route(setup):
    cfg, guard, ledger, ops, search, layout, quote = setup
    mappings = {('Ahmedabad','Paldi (different address)'): 'bus:AMD:PALDI',
                ('Mumbai', DROP): 'bus:BOM:BORIVALI'}
    dynamic = d.make_dynamic_bus_search(guard=guard, point_mappings=mappings,
                                        search_call=search, layout_call=layout, quote_call=quote)
    response = request(with_validated_bus_search(cfg, dynamic, mappings))
    assert response.status_code == 200, response.text
    assert response.json()['routes'] == []
    assert 'quote' not in ops


# ABHIBUS_4F_TERMINAL_TEST
def test_4f_exact_reviewed_terminal_mappings():
    import json
    from pathlib import Path
    import pytest
    from routewise.location_registry import LocationRegistry, Stop, LocationResolutionError
    from routewise.bus_identity_bridge import BusPointResolver, BusIdentityError
    base = Path(__file__).resolve().parents[1] / 'data/external/multimodal_research'
    n = json.loads((base / 'v2_mixed_mode_candidate.json').read_text())
    b = json.loads((base / 'v2_reviewed_bus.json').read_text())
    reg = LocationRegistry(n['version'], tuple(Stop(**s) for s in n['stops']))
    resolver = BusPointResolver(reg, {(x['city'], x['point']): x['stop_id'] for x in b['point_mappings']})
    for x in b['point_mappings']:
        assert resolver.resolve(x['city'], x['point']) == reg.stop(x['stop_id']).provider_code
        with pytest.raises(BusIdentityError):
            resolver.resolve(x['city'], x['point'] + ' nearby')
    assert reg.stop('bus:BLR:MADIWALA_BP').mode == 'BUS'
    assert reg.stop('bus:HYD:KPHB_COLONY_METRO').mode == 'BUS'
    with pytest.raises(LocationResolutionError):
        reg.resolve_unique('Bengaluru', 'BUS')


# ROUTEWISE_4F_PHASE_A_IDENTITY_TEST
def test_4f_provider_terminal_classification_does_not_promote():
    from routewise.location_registry import Stop, LocationRegistry
    from routewise.bus_identity_bridge import BusPointResolver, identify_bus_terminal
    reg = LocationRegistry('phase-a', (
        Stop('bus:BLR:EXISTING', 'Bengaluru', 'BUS', 'ABHIBUS_BLR_EXISTING', 'Reviewed'),
        Stop('bus:HYD:EXISTING', 'Hyderabad', 'BUS', 'ABHIBUS_HYD_EXISTING', 'Reviewed'),
    ))
    resolver = BusPointResolver(reg, {('Bengaluru', 'Reviewed (Exact address)'):
                                       'bus:BLR:EXISTING'})
    reviewed = identify_bus_terminal(resolver, 'Bengaluru', 'Reviewed (Exact address)')
    assert reviewed.status == 'REVIEWED' and reviewed.provider_code == 'ABHIBUS_BLR_EXISTING'
    unknown = identify_bus_terminal(resolver, 'Bengaluru', 'Electronic City (Near gate 2)')
    assert unknown.status == 'PROVISIONAL' and unknown.provider_code is None
    assert unknown.provisional_key == identify_bus_terminal(
        resolver, 'Bengaluru', 'Electronic City (Near gate 2)').provisional_key
    assert unknown.provisional_key != identify_bus_terminal(
        resolver, 'Hyderabad', 'Electronic City (Near gate 2)').provisional_key
    assert identify_bus_terminal(resolver, 'Bengaluru', 'Electronic City').status == 'UNRESOLVED'
    assert identify_bus_terminal(resolver, 'Unknown City', 'Point (Address)').status == 'UNRESOLVED'
    assert len(reg.stops) == 2  # no canonical registration or routing side effects


# ROUTEWISE_V2_DYNAMIC_COVERAGE_ISOLATION_TEST
def test_dynamic_v2_does_not_inherit_curated_coverage(setup, monkeypatch):
    from dataclasses import replace
    from routewise.core import config as config_module
    from types import SimpleNamespace
    monkeypatch.setattr(config_module, 'get_settings', lambda: SimpleNamespace(
        routewise_multi_terminal_enabled=True))
    cfg, guard, reservations, ops, search, layout, quote = setup
    dynamic = d.make_dynamic_bus_search(guard=guard, point_mappings=MAPPINGS,
                                        search_call=search, layout_call=layout,
                                        quote_call=quote)
    bound = with_validated_bus_search(cfg, dynamic, MAPPINGS)
    assert bound.curated_bus_coverage is None
    response = request(bound)
    assert response.status_code == 200, response.text
    assert response.json()['returned_count'] == 1
    assert ops == ['search', 'layout', 'quote']
