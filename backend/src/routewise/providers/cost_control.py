"""In-process credit and call accounting, safe under threads; no network calls."""
from dataclasses import dataclass
from threading import Lock
from .budget import BudgetExceeded

@dataclass(frozen=True)
class Usage:
    calls: int
    credits: int

class CreditLedger:
    """Shared by clients in one process. No persistence or cross-worker guarantee."""
    def __init__(self, max_calls_per_search=10, max_credits_per_search=20,
                 max_calls_total=100, max_credits_total=200):
        values=(max_calls_per_search,max_credits_per_search,max_calls_total,max_credits_total)
        if any(type(v) is not int or v<0 for v in values):
            raise ValueError('Limits must be nonnegative integers')
        self.max_calls_per_search,self.max_credits_per_search,self.max_calls_total,self.max_credits_total=values
        self._lock=Lock()
        self._totals=Usage(0,0)
        self._search={}

    def reserve(self, search_id, credits=1, *, provider=None):
        if not search_id or type(credits) is not int or credits<1:
            raise ValueError('search_id and positive integer credits required')
        with self._lock:
            current=self._search.get(search_id,Usage(0,0))
            total=self._totals
            if (current.calls+1>self.max_calls_per_search or
                current.credits+credits>self.max_credits_per_search or
                total.calls+1>self.max_calls_total or
                total.credits+credits>self.max_credits_total):
                raise BudgetExceeded('Provider call/credit budget exhausted')
            self._search[search_id]=Usage(current.calls+1,current.credits+credits)
            self._totals=Usage(total.calls+1,total.credits+credits)

    def snapshot(self, search_id):
        with self._lock:
            return self._search.get(search_id,Usage(0,0)),self._totals
