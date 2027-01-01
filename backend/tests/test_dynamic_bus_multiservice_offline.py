"""Offline bounded multi-service AbhiBus acceptance, with no MCP calls."""
from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo
import pytest
from routewise import dynamic_bus_discovery as d
from routewise.providers.abhibus_quote import BusSeatQuote

IST = ZoneInfo('Asia/Kolkata')
SEARCH = """| # | Time | Bus | Fare | |
|--:|:--|:--|--:|:--|
| 1 | **7:50 PM** -> 6:35 AM | **Demo A** | **₹800** | |
| 2 | **8:10 PM** -> 7:00 AM | **Demo B** | **₹900** | |
[assistant notes: untrusted]
- option 1 busRef: opaque-1
- option 2 busRef: opaque-2
"""
LAYOUT = """| Fare | Seats |
|--:|:--|
| **₹1,122** | UD1 |
Boarding points (1):
1. Madiwala 5:30 PM (In front of Bharath Petroleum)
Dropping points (1):
1. KPHB Colony Metro Station 6:35 AM (Near Remedy Hospital)
"""
MAPPINGS = {('Bengaluru', 'Madiwala (In front of Bharath Petroleum)'): 'bus:BLR:REVIEWED',
            ('Hyderabad', 'KPHB Colony Metro Station (Near Remedy Hospital)'): 'bus:HYD:REVIEWED'}

def envelope(text):
    return {'source': 'ABHIBUS_MCP', 'data_mode': 'PROVIDER_TEXT_UNVERIFIED', 'text': text}

class Ledger:
    def __init__(self): self.reservations = []
    def reserve(self, search_id, credits, *, provider):
        self.reservations.append((search_id, credits, provider))

class Guard:
    def __init__(self):
        self.persistent_ledger = Ledger()
        self.persistent_providers = frozenset({'bus'})
        self._request_search_id = SimpleNamespace(get=lambda: 'offline-multi')
        self.search_id = 'offline-multi'

def run(monkeypatch, cap, mappings=MAPPINGS):
    guard = Guard()
    monkeypatch.setattr(d, 'make_bus_search', lambda lookup: lookup)
    calls = []
    def search(*args): calls.append(('search', None)); return envelope(SEARCH)
    def layout(ref): calls.append(('layout', ref)); return envelope(LAYOUT)
    def quote(ref, seats, board, drop): calls.append(('quote', ref)); return envelope('quote fixture')
    def normalize(response, **kwargs):
        ref = kwargs['expected_bus_ref']
        # The lower advertised fare has the HIGHER actual quoted fare.
        fare = 150000 if ref == 'opaque-1' else 110000
        return BusSeatQuote(bus_ref=ref, operator='Offline Bus', travel_date=date(2027, 1, 5),
            seat=kwargs['expected_seat'], fare_paise=fare,
            boarding_point=kwargs['expected_boarding'], dropping_point=kwargs['expected_dropping'],
            boarding_at=datetime(2027, 1, 5, 17, 30, tzinfo=IST),
            dropping_at=datetime(2027, 1, 6, 6, 35, tzinfo=IST), taxes_included=True)
    monkeypatch.setattr(d, 'normalize_seat_quote', normalize)
    lookup = d.make_dynamic_bus_search(guard=guard, point_mappings=mappings,
        max_operations=cap, search_call=search, layout_call=layout, quote_call=quote)
    return lookup(origin='Bengaluru', destination='Hyderabad', journey_date=date(2027, 1, 5)), calls, guard

def test_five_operations_compare_two_actual_quotes(monkeypatch):
    quotes, calls, guard = run(monkeypatch, 5)
    assert [q.fare_paise for q in quotes] == [110000, 150000]
    assert [q.bus_ref for q in quotes] == ['opaque-2', 'opaque-1']
    assert len(calls) == 5
    assert len(guard.persistent_ledger.reservations) == 4  # initial search reserved by outer guard

def test_three_operations_keep_one_quote(monkeypatch):
    quotes, calls, guard = run(monkeypatch, 3)
    assert len(quotes) == 1 and len(calls) == 3
    assert len(guard.persistent_ledger.reservations) == 2

def test_unknown_points_do_not_quote(monkeypatch):
    quotes, calls, guard = run(monkeypatch, 5, {('Bengaluru', 'unrelated'): 'bus:BLR:OTHER'})
    assert quotes == ()
    assert [x[0] for x in calls] == ['search', 'layout', 'layout']
    assert len(guard.persistent_ledger.reservations) == 2
