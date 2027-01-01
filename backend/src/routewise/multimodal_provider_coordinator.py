"""Guarded read-only multimodal execution using explicitly injected adapters.

Bus and rail adapters are NOT live integrations. Injected callables must return
normalized OptionPreview objects; missing adapters remain unavailable. The
existing Kiwi bridge is reused for flights. No booking is supported.
"""
from .provider_coordinator import QueryOutcome, ExecutionReport
from .provider_query_planner import QueryPlan, ProviderQuery
from .provider_guard import ProviderGuard
from .providers.guarded_kiwi import guarded_flight_search
from .option_previews import OptionPreview
from .provider_adapters import RailFareFreshnessUnverified, RailCandidateRejected
from .multimodal import Mode


# ROUTEWISE_RAIL_OUTCOME_CLASSIFICATION_PHASE_A

def _availability_only_exclusion(records):
    """Classify only complete, single-cause, fully observed exclusions."""
    summaries = [r for r in records if r.get('kind') == 'SUMMARY']
    trains = [r for r in records if r.get('kind') == 'TRAIN']
    if len(summaries) != 1 or not trains:
        return False
    summary = summaries[0]
    count = summary.get('selected_candidates')
    if (type(count) is not int or count < 1 or count != len(trains)
            or summary.get('rejected_candidates') != count
            or summary.get('provider_incomplete') is not False):
        return False
    return all(
        r.get('availability_exclusion') in ('WAITLIST', 'RAC_NOT_ALLOWED')
        and r.get('availability_cached') is False
        and r.get('availability_eligible') is False
        and r.get('rejection_reason') in ('validation failed', 'validation failed:LEG_COMPOSITION')
        for r in trains
    )


def execute_multimodal_plan(plan: QueryPlan, guard: ProviderGuard, *,
                            flight_search=None, bus_search=None, rail_search=None,
                            allow_live_flights=False, max_executions=20):
    if not isinstance(plan, QueryPlan) or not isinstance(guard, ProviderGuard):
        raise ValueError('QueryPlan and ProviderGuard required')
    if type(max_executions) is not int or not 1 <= max_executions <= 1000:
        raise ValueError('Invalid max_executions')
    adapters={'BUS':('bus',bus_search,Mode.BUS),
              'TRAIN':('rail',rail_search,Mode.TRAIN)}
    inventory, outcomes = [], []
    rail_discovery = []
    attempted=skipped=failed=0
    seen=set()
    for q in plan.queries:
        if not isinstance(q,ProviderQuery):
            raise ValueError('Invalid ProviderQuery')
        key=(q.mode,q.origin.casefold(),q.destination.casefold(),q.journey_date)
        if key in seen:
            skipped+=1
            outcomes.append(QueryOutcome(q,'DUPLICATE',None))
            continue
        seen.add(key)
        if q.mode=='FLIGHT':
            provider='kiwi'
            # No configured flight adapter and no explicit live authorization:
            # unavailable is not a failed provider request or a spent credit.
            if flight_search is None and not allow_live_flights:
                skipped+=1
                outcomes.append(QueryOutcome(q,'PROVIDER_UNAVAILABLE',provider))
                continue
            if attempted >= max_executions:
                skipped+=1
                outcomes.append(QueryOutcome(q,'BUDGET_SKIPPED',provider))
                continue
            attempted+=1
            try:
                result=guarded_flight_search(q,guard,flight_search=flight_search,
                                             allow_live=allow_live_flights)
                values=tuple(result.value)
                if any(not isinstance(x,OptionPreview) or x.mode != Mode.FLIGHT for x in values):
                    raise ValueError('Invalid normalized flight inventory')
            except Exception as exc:
                failed+=1
                outcomes.append(QueryOutcome(q,'FAILED',provider,error_type=type(exc).__name__))
                continue
        elif q.mode in adapters:
            provider, adapter, expected=adapters[q.mode]
            if adapter is None or provider not in guard.policies:
                skipped+=1
                outcomes.append(QueryOutcome(q,'PROVIDER_UNAVAILABLE',provider))
                continue
            if not callable(adapter):
                raise ValueError('Adapter must be callable')
            if attempted >= max_executions:
                skipped+=1
                outcomes.append(QueryOutcome(q,'BUDGET_SKIPPED',provider))
                continue
            attempted+=1
            _rail_trace_holder=[]
            _discovery_start = len(rail_discovery)
            try:
                def execute(query):
                    from .rail_lookup_trace import start, finish, begin_discovery, finish_discovery
                    _rail_trace_token = start()
                    _rail_discovery_token = begin_discovery()
                    try:
                        values=tuple(adapter(origin=query.origin,destination=query.destination,
                                             journey_date=query.journey_date))
                    finally:
                        _rail_trace_holder[:] = finish(_rail_trace_token)
                        rail_discovery.extend(finish_discovery(_rail_discovery_token))
                    if any(not isinstance(x,OptionPreview) or x.mode != expected for x in values):
                        raise ValueError('Invalid normalized inventory')
                    return values
                result=guard.run(provider,q,execute)
                values=tuple(result.value)
            except RailFareFreshnessUnverified:
                # No usable rail inventory; no false provider-transport failure.
                outcomes.append(QueryOutcome(q,'FARE_FRESHNESS_UNVERIFIED',provider))
                continue
            except Exception as exc:
                if (provider == 'rail' and isinstance(exc, RailCandidateRejected)
                        and _availability_only_exclusion(rail_discovery[_discovery_start:])):
                    outcomes.append(QueryOutcome(q, 'NO_ELIGIBLE_INVENTORY', provider))
                    continue
                failed+=1
                if provider == 'rail':
                    from .rail_lookup_trace import failure_type
                    _safe_type = failure_type(_rail_trace_holder, type(exc).__name__)
                else:
                    _safe_type = type(exc).__name__
                outcomes.append(QueryOutcome(q,'FAILED',provider,error_type=_safe_type))
                continue
        else:
            skipped+=1
            outcomes.append(QueryOutcome(q,'PROVIDER_UNAVAILABLE',None))
            continue
        inventory.extend(values)
        outcomes.append(QueryOutcome(q,'OK',provider,len(values),result.from_cache))
    return ExecutionReport(tuple(inventory),tuple(outcomes),attempted,skipped,failed,
                           any(o.status=='BUDGET_SKIPPED' for o in outcomes),
                           rail_discovery=tuple(rail_discovery))
