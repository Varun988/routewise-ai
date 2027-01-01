"""Execute an existing bounded QueryPlan with explicit, injected providers.

No live calls by default. Missing providers are skipped, never synthesized.
The returned inventory is NOT a verified itinerary; callers must run route
construction and availability/transfer checks before displaying routes.
"""
from dataclasses import dataclass
from .provider_query_planner import QueryPlan, ProviderQuery
from .provider_guard import ProviderGuard
from .providers.guarded_kiwi import guarded_flight_search


@dataclass(frozen=True)
class QueryOutcome:
    query: ProviderQuery
    status: str
    provider: str | None
    count: int = 0
    from_cache: bool = False
    error_type: str | None = None


@dataclass(frozen=True)
class ExecutionReport:
    inventory: tuple
    outcomes: tuple[QueryOutcome, ...]
    attempted: int
    skipped: int
    failed: int
    truncated: bool
    rail_discovery: tuple = ()


def execute_query_plan(plan: QueryPlan, guard: ProviderGuard, *,
                       flight_search=None, allow_live=False, max_executions=20):
    """Sequential bounded execution; no retries or concurrent live calls.

    The injection flight_search is for controlled integrations/tests. Without
    it, live Kiwi requires explicit allow_live and the Kiwi environment flag.
    """
    if not isinstance(plan, QueryPlan) or not isinstance(guard, ProviderGuard):
        raise ValueError('QueryPlan and ProviderGuard required')
    if type(max_executions) is not int or not 1 <= max_executions <= 1000:
        raise ValueError('Invalid max_executions')
    outcomes, inventory = [], []
    attempted = skipped = failed = 0
    seen = set()
    for query in plan.queries:
        if not isinstance(query, ProviderQuery):
            raise ValueError('Invalid planned query')
        key = (query.mode, query.origin.casefold(), query.destination.casefold(), query.journey_date)
        if key in seen:
            outcomes.append(QueryOutcome(query, 'DUPLICATE', None))
            skipped += 1
            continue
        seen.add(key)
        if query.mode != 'FLIGHT':
            outcomes.append(QueryOutcome(query, 'PROVIDER_UNAVAILABLE', None))
            skipped += 1
            continue
        if attempted >= max_executions:
            outcomes.append(QueryOutcome(query, 'BUDGET_SKIPPED', 'kiwi'))
            skipped += 1
            continue
        attempted += 1
        try:
            result = guarded_flight_search(query, guard,
                                           flight_search=flight_search,
                                           allow_live=allow_live)
        except Exception as exc:
            # Do not leak provider exception messages or raw response content.
            outcomes.append(QueryOutcome(query, 'FAILED', 'kiwi', error_type=type(exc).__name__))
            failed += 1
            continue
        # Kiwi's adapter returns normalized OptionPreview objects; this layer
        # intentionally does not infer rail/bus legs or local transfer details.
        inventory.extend(result.value)
        outcomes.append(QueryOutcome(query, 'OK', 'kiwi', len(result.value), result.from_cache))
    return ExecutionReport(tuple(inventory), tuple(outcomes), attempted, skipped,
                           failed, any(o.status == 'BUDGET_SKIPPED' for o in outcomes))
