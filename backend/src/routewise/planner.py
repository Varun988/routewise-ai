from __future__ import annotations
from datetime import timedelta
from .models import Service, Itinerary
from .inventory import MockInventory

def discover(services: list[Service], origin: str, destination: str,
             max_transfers: int = 2, min_transfer_minutes: int = 90,
             max_duration_hours: int = 72) -> list[tuple[Service, ...]]:
    """Enumerate bounded, time-feasible, cycle-free itineraries using local schedules."""
    if origin == destination:
        return []
    by_origin: dict[str, list[Service]] = {}
    for s in services:
        if s.arrive <= s.depart or s.estimated_fare < 0:
            continue
        by_origin.setdefault(s.origin, []).append(s)
    for departures in by_origin.values():
        departures.sort(key=lambda s: (s.depart, s.estimated_fare))
    found: list[tuple[Service, ...]] = []
    def walk(city: str, legs: tuple[Service, ...], visited: frozenset[str]):
        if city == destination and legs:
            found.append(legs)
            return
        if len(legs) >= max_transfers + 1:
            return
        for s in by_origin.get(city, []):
            if s.destination in visited:
                continue
            if legs:
                # Conservative single minimum; later use terminal/mode-specific buffers.
                if s.depart < legs[-1].arrive + timedelta(minutes=min_transfer_minutes):
                    continue
                first_depart = legs[0].depart
            else:
                first_depart = s.depart
            if s.arrive - first_depart > timedelta(hours=max_duration_hours):
                continue
            walk(s.destination, legs+(s,), visited | {s.destination})
    walk(origin, (), frozenset({origin}))
    return found

def rank(services: list[Service], origin: str, destination: str,
         budget: int = 25, candidate_limit: int = 10, allow_rac: bool = False,
         max_transfers: int = 2, min_transfer_minutes: int = 90,
         max_duration_hours: int = 72) -> tuple[list[Itinerary], dict]:
    if budget < 0 or candidate_limit < 0:
        raise ValueError('budget and candidate_limit must be nonnegative')
    candidates = discover(services, origin, destination, max_transfers,
                          min_transfer_minutes, max_duration_hours)
    candidates.sort(key=lambda legs: (sum(s.estimated_fare for s in legs),
                                      (legs[-1].arrive-legs[0].depart).total_seconds(),
                                      len(legs)))
    inventory = MockInventory()
    accepted: list[Itinerary] = []
    checked = 0
    for legs in candidates[:candidate_limit]:
        # A hard API budget: don't start an itinerary we cannot fully check.
        needed = sum(s.id not in inventory.cache for s in legs)
        if inventory.calls + needed > budget:
            continue
        checked += 1
        quotes = [inventory.quote(s) for s in legs]
        if any(status != 'AVAILABLE' and not (allow_rac and status == 'RAC')
               for _, status in quotes):
            continue
        accepted.append(Itinerary(legs, sum(price for price, _ in quotes),
                                  int((legs[-1].arrive-legs[0].depart).total_seconds()/60),
                                  sum(s.estimated_fare for s in legs)))
    accepted.sort(key=lambda r: (r.total_fare, r.duration_minutes, len(r.legs)))
    return accepted, {'discovered': len(candidates), 'checked': checked,
                      'unique_inventory_calls': inventory.calls,
                      'candidate_limit': candidate_limit, 'api_budget': budget,
                      'coverage': 'bounded heuristic; not a global cheapest guarantee'}
