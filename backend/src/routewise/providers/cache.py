from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass(frozen=True)
class QuoteResult:
    quote: object
    cache_hit: bool
    age_seconds: float

class CachedRailClient:
    def __init__(self, provider, budget, ttl_seconds=60):
        if ttl_seconds < 0:
            raise ValueError('TTL must be nonnegative')
        self.provider, self.budget, self.ttl_seconds = provider, budget, ttl_seconds
        self._cache = {}

    def quote(self, query, *, now=None):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('now must be timezone-aware')
        if query in self._cache:
            quote, stored = self._cache[query]
            age = (now - stored).total_seconds()
            if 0 <= age < self.ttl_seconds:
                return QuoteResult(quote, True, age)
        self.budget.consume()
        quote = self.provider.quote(query)
        self._cache[query] = (quote, now)
        return QuoteResult(quote, False, 0.0)
