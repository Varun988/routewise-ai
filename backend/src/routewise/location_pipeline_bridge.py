"""Exact identity boundary between graph queries and provider-shaped previews.

Pure transformations: does not execute providers or alter the live pipeline.
Stops are explicit registry IDs; provider codes are transport-specific.
"""
from dataclasses import dataclass, replace
from .location_registry import LocationRegistry, LocationResolutionError
from .provider_query_planner import QueryPlan, ProviderQuery
from .option_previews import OptionPreview


@dataclass(frozen=True)
class ResolvedQueryPlan:
    plan: QueryPlan
    source_queries: tuple
    # One source ProviderQuery for each resolved query in plan.queries.


def resolve_query_plan(plan, registry):
    """Fail before provider calls; opt-in bounded reviewed terminal expansion."""
    from .core.config import get_settings
    if get_settings().routewise_multi_terminal_enabled:
        from .multi_terminal_resolution import expand_reviewed_terminal_queries
        return expand_reviewed_terminal_queries(plan, registry)
    if not isinstance(plan, QueryPlan) or not isinstance(registry, LocationRegistry):
        raise LocationResolutionError('QueryPlan and LocationRegistry required')
    resolved, originals, seen = [], [], set()
    for q in plan.queries:
        if not isinstance(q, ProviderQuery):
            raise LocationResolutionError('Invalid planned query')
        new = registry.provider_query(q)
        key = (new.mode, new.origin, new.destination, new.journey_date)
        if key in seen:
            continue
        seen.add(key)
        resolved.append(new)
        originals.append(q)
    if len(resolved) > plan.budget:
        raise LocationResolutionError('Resolved query budget exceeded')
    return ResolvedQueryPlan(replace(plan, queries=tuple(resolved)), tuple(originals))


def _provider_stop(registry, mode, code):
    matches = [s for s in registry.stops if s.mode == mode and
               s.provider_code.casefold() == code.strip().casefold()]
    if len(matches) != 1:
        raise LocationResolutionError('Unknown or ambiguous provider stop code')
    return matches[0]


def canonicalize_previews(previews, registry):
    """Map provider codes to exact registry stop IDs; reject unrecognized stops.

    The caller must ensure these previews came from validated provider adapters.
    This function does not attest availability, price freshness, or booking.
    """
    if not isinstance(registry, LocationRegistry):
        raise LocationResolutionError('LocationRegistry required')
    items = tuple(previews)
    if len(items) > 1000:
        raise LocationResolutionError('Too many preview records')
    output = []
    for item in items:
        if not isinstance(item, OptionPreview):
            raise LocationResolutionError('OptionPreview required')
        mode = item.mode.value
        a = _provider_stop(registry, mode, item.origin_stop)
        b = _provider_stop(registry, mode, item.destination_stop)
        if a.stop_id.casefold() == b.stop_id.casefold():
            raise LocationResolutionError('Identical preview endpoints')
        output.append(replace(item, origin_stop=a.stop_id, destination_stop=b.stop_id))
    return tuple(output)


def exact_endpoints(registry, origin, destination):
    """Resolve city-level endpoints only when each has one configured stop.

    Multi-mode city-level routing needs an explicit access/egress policy later.
    """
    if not isinstance(registry, LocationRegistry):
        raise LocationResolutionError('LocationRegistry required')
    def resolve(name):
        try:
            return registry.stop(name).stop_id
        except LocationResolutionError:
            city = registry.city(name)
            matches = [s for s in registry.stops if s.city.casefold() == city]
            if len(matches) != 1:
                raise LocationResolutionError('Ambiguous city endpoint: choose exact stop')
            return matches[0].stop_id
    a, b = resolve(origin), resolve(destination)
    if a.casefold() == b.casefold():
        raise LocationResolutionError('Identical endpoints')
    return a, b
