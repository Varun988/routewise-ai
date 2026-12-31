"""Bounded, deduplicated, cache-aware quote lookups; offline callable transport."""
from dataclasses import dataclass
from datetime import datetime,timezone
from threading import Lock
from .base import ProviderError
from .budget import BudgetExceeded

@dataclass(frozen=True)
class Lookup:
    provider: str
    query: object  # immutable/hashable normalized query, including date/class/quota
    credits: int = 1

@dataclass(frozen=True)
class BatchResult:
    quotes: dict
    errors: dict
    requested: int
    unique: int
    executed: int
    cache_hits: int
    incomplete: bool

class RequestPlanner:
    """One-process cache; lock covers lookup to prevent concurrent duplicate calls.

    Not for real HTTP until timeout/retry and distributed budgets are implemented.
    """
    def __init__(self, providers, ledger, ttl_seconds=60):
        if ttl_seconds<0:raise ValueError('TTL must be nonnegative')
        self.providers=dict(providers)
        self.ledger=ledger
        self.ttl_seconds=ttl_seconds
        self._cache={}
        self._lock=Lock()

    def execute(self, search_id, lookups, *, now=None):
        now=now or datetime.now(timezone.utc)
        if now.tzinfo is None:raise ValueError('Timezone-aware now required')
        items=list(lookups)
        unique=list(dict.fromkeys(items))
        quotes={};errors={};executed=0;hits=0
        for item in unique:
            if type(item.credits) is not int or item.credits<1:
                errors[item]='invalid credit cost';continue
            with self._lock:
                cached=self._cache.get(item)
                if cached and 0<=(now-cached[1]).total_seconds()<self.ttl_seconds:
                    quotes[item]=cached[0];hits+=1;continue
                provider=self.providers.get(item.provider)
                if provider is None:
                    errors[item]='provider not configured';continue
                try:
                    self.ledger.reserve(search_id,item.credits,provider=item.provider)
                except BudgetExceeded:
                    errors[item]='budget exhausted';continue
                executed+=1
                try:
                    quote=provider.quote(item.query)
                except ProviderError as exc:
                    category=getattr(exc,'category',None)
                    allowed={'HTTP_400','HTTP_401','HTTP_403','HTTP_404','HTTP_429','HTTP_5XX','HTTP_OTHER','TIMEOUT','NETWORK','BAD_JSON','BAD_RESPONSE','TOO_LARGE','DISABLED','NO_CREDENTIAL'}
                    errors[item]=category if category in allowed else type(exc).__name__
                    continue
                # Failed calls consume budget; no failure caching.
                self._cache[item]=(quote,now)
                quotes[item]=quote
        result=BatchResult(quotes,errors,len(items),len(unique),executed,hits,bool(errors))
        if errors:
            from ..rail_lookup_trace import capture
            capture(errors)
        return result


def plan_unique_routes(routes, query_mapping, *, credits_by_mode=None):
    """Deduplicate legs across routes; mapping (mode, service_id) -> normalized query.

    Candidate order determines lookup priority; caller should rank candidates first.
    Missing mappings are omitted here but must fail closed in journey validation.
    """
    costs=credits_by_mode or {'train':1,'bus':1,'flight':1}
    out=[];seen=set()
    for route in routes:
        for leg in route.get('legs',[]):
            if leg.get('kind')!='INTERCITY':continue
            mode=leg.get('mode');service=leg.get('service_id')
            query=query_mapping.get((mode,service))
            if query is None:continue
            item=Lookup(mode,query,costs.get(mode,1))
            if item not in seen:seen.add(item);out.append(item)
    return out
