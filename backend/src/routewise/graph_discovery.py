"""Offline route-topology shortlist. Estimates are hints, never live fares.

This stage discovers possible city sequences only. The caller must obtain actual
OptionPreview inventory, explicit LocalTransfer data, and run existing v0.10.0
feasibility and v0.10.1 preference checks before presenting itineraries.
"""
from dataclasses import dataclass
from heapq import heappush, heappop
from itertools import count
from math import isfinite


class GraphDiscoveryError(ValueError):
    pass


def _city(value):
    if not isinstance(value, str) or not value.strip():
        raise GraphDiscoveryError('Nonempty city required')
    return value.strip().casefold()


@dataclass(frozen=True)
class NetworkEdge:
    origin: str
    destination: str
    mode: str
    estimated_fare_paise: int
    estimated_duration_minutes: int

    def __post_init__(self):
        _city(self.origin)
        _city(self.destination)
        if _city(self.origin) == _city(self.destination):
            raise GraphDiscoveryError('Self-loop is not useful')
        if not isinstance(self.mode, str) or self.mode.strip().upper() not in ('TRAIN', 'BUS', 'FLIGHT'):
            raise GraphDiscoveryError('Unknown mode')
        if type(self.estimated_fare_paise) is not int or self.estimated_fare_paise < 0:
            raise GraphDiscoveryError('Invalid estimated fare')
        if type(self.estimated_duration_minutes) is not int or self.estimated_duration_minutes <= 0:
            raise GraphDiscoveryError('Invalid estimated duration')


@dataclass(frozen=True)
class GraphPath:
    edges: tuple[NetworkEdge, ...]
    estimated_fare_paise: int
    estimated_duration_minutes: int

    @property
    def cities(self):
        return (self.edges[0].origin,) + tuple(edge.destination for edge in self.edges)


@dataclass(frozen=True)
class DiscoveryResult:
    paths: tuple[GraphPath, ...]
    expansions: int
    truncated: bool


def discover_paths(edges, origin, destination, *, optimize='CHEAPEST',
                   max_legs=3, max_expansions=5000, max_results=10,
                   max_fare_paise=None, max_duration_minutes=None,
                   allowed_modes=('TRAIN', 'BUS', 'FLIGHT')):
    """Uniform-cost bounded path enumeration on nonnegative estimated weights.

    The priority queue favors cost or duration. It is not an exact optimizer
    for real services, and its estimates omit station transfers and waiting.
    """
    start, goal = _city(origin), _city(destination)
    if start == goal:
        raise GraphDiscoveryError('Origin and destination must differ')
    if optimize not in ('CHEAPEST', 'FASTEST'):
        raise GraphDiscoveryError('Unknown optimization objective')
    for value, name in ((max_legs, 'max_legs'), (max_expansions, 'max_expansions'), (max_results, 'max_results')):
        if type(value) is not int or value < 1 or value > 100000:
            raise GraphDiscoveryError('Invalid ' + name)
    for value, name in ((max_fare_paise, 'max_fare_paise'), (max_duration_minutes, 'max_duration_minutes')):
        if value is not None and (type(value) is not int or value < 0):
            raise GraphDiscoveryError('Invalid ' + name)
    modes = set(allowed_modes)
    if not modes or any(mode not in ('TRAIN', 'BUS', 'FLIGHT') for mode in modes):
        raise GraphDiscoveryError('Invalid allowed modes')
    adjacency = {}
    for edge in edges:
        if not isinstance(edge, NetworkEdge):
            raise GraphDiscoveryError('NetworkEdge required')
        if edge.mode.strip().upper() in modes:
            adjacency.setdefault(_city(edge.origin), []).append(edge)
    for items in adjacency.values():
        items.sort(key=lambda e: (_city(e.destination), e.mode, e.estimated_fare_paise, e.estimated_duration_minutes))
    serial = count()
    heap = [(0, 0, next(serial), start, (start,), (), 0, 0)]
    found = []
    expansions = 0
    while heap and expansions < max_expansions and len(found) < max_results:
        _, _, _, city, visited, path, fare, duration = heappop(heap)
        expansions += 1
        if city == goal:
            found.append(GraphPath(path, fare, duration))
            continue
        if len(path) >= max_legs:
            continue
        for edge in adjacency.get(city, ()):
            nxt = _city(edge.destination)
            if nxt in visited:
                continue
            new_fare = fare + edge.estimated_fare_paise
            new_duration = duration + edge.estimated_duration_minutes
            if max_fare_paise is not None and new_fare > max_fare_paise:
                continue
            if max_duration_minutes is not None and new_duration > max_duration_minutes:
                continue
            primary, secondary = ((new_fare, new_duration) if optimize == 'CHEAPEST'
                                  else (new_duration, new_fare))
            heappush(heap, (primary, secondary, next(serial), nxt,
                            visited + (nxt,), path + (edge,), new_fare, new_duration))
    return DiscoveryResult(tuple(found), expansions, bool(heap))
