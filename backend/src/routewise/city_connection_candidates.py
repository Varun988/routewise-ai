"""Unverified city-level intercity ticket combinations; no local travel modeled."""
from datetime import timedelta
from .multimodal import Mode


def find_city_candidates(inventory, registry, origin, destination, preferences, limit=10):
    def stop_or_none(name):
        try:
            return registry.stop(name)
        except Exception:
            return None

    first = stop_or_none(origin)
    last = stop_or_none(destination)
    source = first.city.casefold() if first else registry.city(origin)
    target = last.city.casefold() if last else registry.city(destination)
    options = []
    for leg in inventory:
        a = registry.stop(leg.origin_stop)
        b = registry.stop(leg.destination_stop)
        if a.city.casefold() == b.city.casefold() or leg.mode not in preferences.allowed_modes:
            continue
        status = leg.availability_status.upper()
        # Waitlisted, RAC and unknown-status trains are excluded by default.
        if leg.mode == Mode.TRAIN and status != 'AVAILABLE':
            continue
        if leg.mode != Mode.TRAIN and status not in ('AVAILABLE', 'UNCONFIRMED'):
            continue
        if status == 'UNCONFIRMED' and not preferences.allow_unknown_availability:
            continue
        options.append((leg, a.city.casefold(), b.city.casefold()))
    options.sort(key=lambda item: (item[0].departure, item[0].fare_paise))
    found = []
    seen = set()
    expansions = 0

    def walk(city, path, visited):
        nonlocal expansions
        if expansions >= 20000:
            return
        if city == target and path:
            if last and path[-1].destination_stop.casefold() != last.stop_id.casefold():
                return
            connections = []
            for prev, nxt in zip(path, path[1:]):
                if prev.destination_stop.casefold() != nxt.origin_stop.casefold():
                    connections.append({
                        'city': registry.stop(prev.destination_stop).city,
                        'arrival_stop': prev.destination_stop,
                        'departure_stop': nxt.origin_stop,
                        'local_travel_required': True,
                        'local_travel_time_known': False,
                        'local_travel_fare_included': False,
                        'feasibility': 'UNVERIFIED'})
            if not connections:
                return
            fare = sum(x.fare_paise for x in path)
            elapsed = int((path[-1].arrival - path[0].departure).total_seconds() // 60)
            if preferences.max_fare_paise is not None and fare > preferences.max_fare_paise:
                return
            if preferences.max_duration_minutes is not None and elapsed > preferences.max_duration_minutes:
                return
            if preferences.arrive_by is not None and path[-1].arrival > preferences.arrive_by:
                return
            key = tuple((x.provider, x.service_id, x.departure, x.arrival) for x in path)
            if key in seen:
                return
            seen.add(key)
            found.append({
                'intercity_fare_paise': sum(x.fare_paise for x in path),
                'elapsed_minutes': int((path[-1].arrival - path[0].departure).total_seconds() // 60),
                'fare_scope': 'INTERCITY_TICKETS_ONLY',
                'schedule_feasible': False,
                'connection_feasibility': 'UNVERIFIED',
                'verified_itinerary': False,
                'booking_guaranteed': False,
                'local_travel_cost_included': False,
                'local_connections': connections,
                'legs': [{
                    'mode': x.mode.value, 'provider': x.provider, 'service_id': x.service_id,
                    'origin_stop': x.origin_stop, 'destination_stop': x.destination_stop,
                    'departure': x.departure.isoformat(), 'arrival': x.arrival.isoformat(),
                    'fare_paise': x.fare_paise, 'availability': x.availability_status,
                    'data_mode': x.data_mode, 'observed_at': x.observed_at.isoformat()
                } for x in path]})
            return
        if len(path) >= min(preferences.max_transfers + 1, 4):
            return
        for leg, a, b in options:
            if expansions >= 20000:
                return
            if a != city or b in visited:
                continue
            if not path:
                if first and leg.origin_stop.casefold() != first.stop_id.casefold():
                    continue
            else:
                if leg.departure <= path[-1].arrival:
                    continue
                if leg.departure - path[-1].arrival > timedelta(hours=12):
                    continue
                if leg.arrival - path[0].departure > timedelta(days=7):
                    continue
            expansions += 1
            walk(b, path + (leg,), visited | {b})

    walk(source, (), {source})
    if preferences.priority == 'FASTEST':
        found.sort(key=lambda x: (x['elapsed_minutes'], x['intercity_fare_paise']))
    else:
        found.sort(key=lambda x: (x['intercity_fare_paise'], x['elapsed_minutes']))
    return tuple(found[:limit])
