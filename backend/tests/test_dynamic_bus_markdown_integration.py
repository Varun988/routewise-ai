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
