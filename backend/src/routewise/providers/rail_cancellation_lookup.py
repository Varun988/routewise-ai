"""Budgeted cancellation lookup. The endpoint returns its own daily date."""
from dataclasses import dataclass
from .rail_http import RailOperation
from .request_planner import Lookup
from .rail_cancellation import CancellationDecision, check_cancellation

@dataclass(frozen=True)
class CancellationLookupResult:
    decision: CancellationDecision
    executed: int
    cache_hits: int
    incomplete: bool

def complete(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get('trains'), list):
        return False
    rows = payload['trains']
    total = payload.get('total')
    full = payload.get('fullyCancelledCount')
    partial = payload.get('partiallyCancelledCount')
    if any(type(x) is not int or x < 0 for x in (total, full, partial)):
        return False
    if total != len(rows) or full + partial != total or any(not isinstance(r, dict) for r in rows):
        return False
    return (sum(r.get('cancellationType') == 'FULLY_CANCELLED' and r.get('isPartial') is False for r in rows) == full
            and sum(r.get('cancellationType') == 'PARTIALLY_CANCELLED' and r.get('isPartial') is True for r in rows) == partial)

def lookup_cancellation(planner, search_id, *, train_number, service_date, boarding, destination, station_codes, now=None):
    """Requires a planner configured with an enforced credit ledger."""
    item = Lookup('train', RailOperation('cancellation', ()))
    batch = planner.execute(search_id, [item], now=now)
    if item not in batch.quotes:
        return CancellationLookupResult(CancellationDecision(False, 'cancellation lookup unavailable'), batch.executed, batch.cache_hits, True)
    payload = batch.quotes[item]
    if not complete(payload):
        return CancellationLookupResult(CancellationDecision(False, 'incomplete cancellation list'), batch.executed, batch.cache_hits, True)
    decision = check_cancellation(payload, train_number=train_number, service_date=service_date,
                                  boarding=boarding, destination=destination, station_codes=station_codes, now=now)
    return CancellationLookupResult(decision, batch.executed, batch.cache_hits, batch.incomplete)
