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


# ROUTEWISE_V2_TERMINAL_BUDGET_SELECTION
def select_bounded_terminal_paths(paths, journey_date, registry, *, max_queries, max_paths=10, available_modes=None, curated_bus_coverage=None):
    """Select whole graph paths against the *resolved terminal* query budget.

    The existing strict expansion function remains unchanged for direct callers.
    A path that cannot fit is skipped in full; no partial leg is authorized.
    """
    from routewise.provider_query_planner import QueryPlan, plan_provider_queries
    from routewise.location_pipeline_bridge import ResolvedQueryPlan
    if type(max_queries) is not int or not 1 <= max_queries <= 1000:
        raise ValueError('Invalid terminal query budget')
    if type(max_paths) is not int or not 1 <= max_paths <= 1000:
        raise ValueError('Invalid max_paths')
    paths = tuple(paths)
    if available_modes is not None:
        available_modes = frozenset(available_modes)
        if not available_modes <= {'TRAIN', 'BUS', 'FLIGHT'}:
            raise ValueError('Invalid available provider modes')
    selected, city_queries, terminal_queries, originals = [], [], [], []
    city_seen, terminal_seen = set(), set()
    skipped = 0
    for index, path in enumerate(paths):
        if index >= max_paths:
            skipped += len(paths) - index
            break
        if available_modes is not None and any(
                edge.mode.strip().upper() not in available_modes
                for edge in path.edges):
            skipped += 1
            continue
        if curated_bus_coverage is not None and not path_has_curated_bus_coverage(
                path, journey_date, curated_bus_coverage):
            skipped += 1
            continue
        one = plan_provider_queries((path,), journey_date,
                                    max_queries=max_queries, max_paths=1)
        if not one.selected_paths:
            skipped += 1
            continue
        # Keep the existing query planner, but do not authorize dates absent
        # from the reviewed curated bus selection. Other modes are unchanged.
        if curated_bus_coverage is not None:
            one = replace(one, queries=tuple(
                q for q in one.queries
                if q.mode.strip().upper() != 'BUS' or
                (q.origin.strip().casefold(), q.destination.strip().casefold(),
                 q.journey_date.isoformat()) in curated_bus_coverage))
        try:
            expanded = expand_reviewed_terminal_queries(one, registry)
        except LocationResolutionError as exc:
            # Only a budget overflow is a skippable path. Invalid identities,
            # ambiguous terminals, and excessive fanout still fail closed.
            if str(exc) == 'Multi-terminal query budget exceeded; no calls made':
                skipped += 1
                continue
            raise
        fresh = []
        for query, source in zip(expanded.plan.queries, expanded.source_queries):
            key = (query.mode, query.origin, query.destination, query.journey_date)
            if key not in terminal_seen:
                fresh.append((key, query, source))
        if len(terminal_queries) + len(fresh) > max_queries:
            skipped += 1
            continue
        selected.append(path)
        for query in one.queries:
            key = (query.mode, query.origin, query.destination, query.journey_date)
            if key not in city_seen:
                city_seen.add(key)
                city_queries.append(query)
        for key, query, source in fresh:
            terminal_seen.add(key)
            terminal_queries.append(query)
            originals.append(source)
    raw = QueryPlan(tuple(city_queries), tuple(selected), skipped,
                    skipped > 0, max_queries)
    resolved = ResolvedQueryPlan(
        QueryPlan(tuple(terminal_queries), tuple(selected), skipped,
                  skipped > 0, max_queries), tuple(originals))
    return raw, resolved


# ROUTEWISE_V2_CURATED_BUS_COVERAGE
def path_has_curated_bus_coverage(path, journey_date, coverage):
    """Check exact curated city/date keys, never quote or infer inventory.

    Later legs have tentative dates (day 0 or 1), so a matching selection
    means only that the path is eligible to query, not schedule feasible.
    """
    from datetime import date, datetime, timedelta
    if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
        raise ValueError('Travel date required')
    if not isinstance(coverage, (set, frozenset)):
        raise ValueError('Curated coverage set required')
    for index, edge in enumerate(path.edges):
        if edge.mode.strip().upper() != 'BUS':
            continue
        a, b = edge.origin.strip().casefold(), edge.destination.strip().casefold()
        dates = (journey_date,) if index == 0 else (
            journey_date, journey_date + timedelta(days=1))
        if not any((a, b, day.isoformat()) in coverage for day in dates):
            return False
    return True
