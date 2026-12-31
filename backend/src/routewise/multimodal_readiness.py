"""Offline, bounded graph/provider readiness checks. Never calls providers.

This is a preflight check, not proof of available journeys, fares or transfers.
"""
from collections import deque
from dataclasses import dataclass
from typing import Any

MODES = frozenset({'TRAIN', 'BUS', 'FLIGHT'})

@dataclass(frozen=True)
class Readiness:
    origin: str
    destination: str
    reachable: bool
    graph_paths: tuple
    missing_modes: tuple
    unbound_modes: tuple
    truncated: bool
    live_verified: bool = False


def _field(value: Any, name: str):
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _name(value):
    if hasattr(value, 'value'):
        value = value.value
    return str(value).strip().upper() if value is not None else ''


def inspect(config, origin, destination, *, allowed_modes=('TRAIN','BUS','FLIGHT'),
            max_transfers=2, max_paths=20, max_states=5000):
    """Explore reviewed graph edges without provider calls or fabricated inventory.

    Paths are city-level candidates only. Transfer terminal feasibility and live
    inventory must be verified separately by the existing deterministic engine.
    """
    if not isinstance(origin,str) or not origin.strip() or not isinstance(destination,str) or not destination.strip():
        raise ValueError('Origin and destination required')
    if type(max_transfers) is not int or not 0 <= max_transfers <= 6:
        raise ValueError('Invalid max_transfers')
    if type(max_paths) is not int or not 1 <= max_paths <= 100:
        raise ValueError('Invalid max_paths')
    if type(max_states) is not int or not 1 <= max_states <= 100000:
        raise ValueError('Invalid max_states')
    modes=tuple(_name(m) for m in allowed_modes)
    if not modes or len(set(modes)) != len(modes) or any(m not in MODES for m in modes):
        raise ValueError('Invalid allowed modes')
    start=origin.strip().casefold(); end=destination.strip().casefold()
    edges=getattr(config,'edges',())
    graph={}
    present=set()
    for edge in edges:
        mode=_name(_field(edge,'mode'))
        a=_field(edge,'origin'); b=_field(edge,'destination')
        if not isinstance(a,str) or not isinstance(b,str) or not a.strip() or not b.strip() or mode not in MODES:
            continue
        present.add(mode)
        if mode in modes:
            graph.setdefault(a.strip().casefold(),[]).append((b.strip().casefold(),mode))
    adapters={'TRAIN':getattr(config,'rail_search',None),
              'BUS':getattr(config,'bus_search',None),
              'FLIGHT':getattr(config,'flight_search',None)}
    missing=tuple(m for m in modes if m not in present)
    unbound=tuple(m for m in modes if not callable(adapters[m]))
    # A path has at most max_transfers + 1 intercity legs.
    queue=deque([(start, (), frozenset((start,)))])
    paths=[]; examined=0
    while queue and len(paths)<max_paths and examined<max_states:
        city,legs,seen=queue.popleft(); examined+=1
        if city==end and legs:
            paths.append(legs)
            continue
        if len(legs)>=max_transfers+1:
            continue
        for nxt,mode in graph.get(city,()):
            if nxt in seen:
                continue
            queue.append((nxt,legs+((city,nxt,mode),),seen|{nxt}))
    return Readiness(origin.strip(),destination.strip(),bool(paths),tuple(paths),
                     missing,unbound,bool(queue),False)
