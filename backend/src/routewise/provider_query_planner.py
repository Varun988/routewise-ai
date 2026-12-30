"""Plan read-only provider searches from graph paths; NEVER execute them.

The requested travel date is exact only for a first leg. For later legs it is
an exploratory calendar date, not a verified departure date. Real itinerary
construction must use provider schedules and the connection feasibility engine.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from .graph_discovery import GraphPath


class QueryPlanError(ValueError):
    pass


@dataclass(frozen=True)
class ProviderQuery:
    mode: str
    origin: str
    destination: str
    journey_date: date
    tentative_date: bool
    # The planner does not assume a city is a valid airport/station code.


@dataclass(frozen=True)
class QueryPlan:
    queries: tuple[ProviderQuery, ...]
    selected_paths: tuple[GraphPath, ...]
    skipped_paths: int
    truncated: bool
    budget: int


def plan_provider_queries(paths, journey_date, *, max_queries=20,
                          max_paths=10, onward_day_offsets=(0, 1),
                          supported_modes=('TRAIN', 'BUS', 'FLIGHT')):
    """Greedy all-or-nothing path selection with cross-path query deduplication.

    Paths must already be ordered by the chosen estimated objective. No API
    calls, fare claims, availability claims, or station-code guesses occur.
    """
    if not isinstance(journey_date, date) or isinstance(journey_date, __import__('datetime').datetime):
        raise QueryPlanError('journey_date must be a date')
    if type(max_queries) is not int or not 1 <= max_queries <= 1000:
        raise QueryPlanError('Invalid max_queries')
    if type(max_paths) is not int or not 1 <= max_paths <= 1000:
        raise QueryPlanError('Invalid max_paths')
    if not isinstance(onward_day_offsets, (tuple, list)) or not onward_day_offsets:
        raise QueryPlanError('Invalid onward_day_offsets')
    if any(type(n) is not int or n < 0 or n > 7 for n in onward_day_offsets):
        raise QueryPlanError('Invalid onward_day_offsets')
    offsets = tuple(dict.fromkeys(onward_day_offsets))
    modes = set(supported_modes)
    if not modes or not modes <= {'TRAIN', 'BUS', 'FLIGHT'}:
        raise QueryPlanError('Invalid supported_modes')
    queries, seen, selected = [], set(), []
    skipped = 0
    path_list = tuple(paths)
    for index, path in enumerate(path_list):
        if index >= max_paths:
            skipped += len(path_list) - index
            break
        if not isinstance(path, GraphPath) or not path.edges:
            raise QueryPlanError('GraphPath required')
        required = []
        for leg_index, edge in enumerate(path.edges):
            mode = edge.mode.strip().upper()
            if mode not in modes:
                required = None
                break
            days = (0,) if leg_index == 0 else offsets
            for day in days:
                try:
                    day_value = journey_date + timedelta(days=day)
                except OverflowError as exc:
                    raise QueryPlanError('Date out of range') from exc
                required.append(ProviderQuery(mode, edge.origin.strip().casefold(),
                                              edge.destination.strip().casefold(),
                                              day_value, leg_index > 0))
        if required is None:
            skipped += 1
            continue
        new = [q for q in dict.fromkeys(required) if (q.mode, q.origin, q.destination, q.journey_date) not in seen]
        if len(queries) + len(new) > max_queries:
            skipped += 1
            continue
        for q in new:
            seen.add((q.mode, q.origin, q.destination, q.journey_date))
            queries.append(q)
        selected.append(path)
    return QueryPlan(tuple(queries), tuple(selected), skipped,
                     skipped > 0, max_queries)
