"""Bounded multi-terminal expansion for existing reviewed provider query plans.

This module does not create new city paths or call providers. It resolves each
already-planned city/mode leg to reviewed terminal pairs, then deduplicates.
"""
from dataclasses import replace
from routewise.location_registry import LocationRegistry, LocationResolutionError
from routewise.provider_query_planner import ProviderQuery, QueryPlan


def expand_reviewed_terminal_queries(plan, registry, *, max_per_city_mode=2):
    from routewise.location_pipeline_bridge import ResolvedQueryPlan
    if not isinstance(plan, QueryPlan) or not isinstance(registry, LocationRegistry):
        raise LocationResolutionError('QueryPlan and LocationRegistry required')
    if type(max_per_city_mode) is not int or not 1 <= max_per_city_mode <= 2:
        raise LocationResolutionError('Invalid terminal fanout cap')
    resolved, originals, seen = [], [], set()
    for q in plan.queries:
        if not isinstance(q, ProviderQuery):
            raise LocationResolutionError('ProviderQuery required')
        mode = q.mode.strip().upper()
        starts = registry.candidates(q.origin, mode)
        ends = registry.candidates(q.destination, mode)
        if len(starts) > max_per_city_mode or len(ends) > max_per_city_mode:
            raise LocationResolutionError('Too many reviewed terminals; specify exact stop')
        for a in starts:
            for b in ends:
                if a.stop_id.casefold() == b.stop_id.casefold():
                    continue
                new = ProviderQuery(mode, a.provider_code, b.provider_code,
                                    q.journey_date, q.tentative_date)
                key = (new.mode, new.origin, new.destination, new.journey_date)
                if key in seen:
                    continue
                if len(resolved) >= plan.budget:
                    raise LocationResolutionError('Multi-terminal query budget exceeded; no calls made')
                seen.add(key)
                resolved.append(new)
                originals.append(q)
    return ResolvedQueryPlan(replace(plan, queries=tuple(resolved)), tuple(originals))
