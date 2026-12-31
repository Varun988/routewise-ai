"""Conservative, bounded path diversity and fare comparison for city routes."""

def diversify_paths(paths):
    """Preserve cheapest estimated path, then sample distinct path signatures.

    Does not claim global optimality; only changes order of already discovered paths.
    """
    paths = tuple(paths)
    if not paths:
        return paths
    chosen = [paths[0]]
    remaining = list(paths[1:])
    used = {signature(paths[0])}
    while remaining:
        different = next((i for i, p in enumerate(remaining) if signature(p) not in used), None)
        index = different if different is not None else 0
        selected = remaining.pop(index)
        chosen.append(selected)
        used.add(signature(selected))
    return tuple(chosen)


def signature(path):
    return (len(path.edges), tuple(e.mode.upper() for e in path.edges),
            tuple(e.destination.casefold() for e in path.edges[:-1]))


def compare_intercity_fares(routes, candidates, priority, limit=10):
    """Compare quoted leg sums, NOT confirmed journey costs or feasibility."""
    output = []
    for route in routes:
        output.append({
            'category': 'STRICT_ROUTE_PREVIEW',
            'intercity_fare_paise': sum(leg.fare_paise for leg in route.legs),
            'elapsed_minutes': route.duration_minutes,
            'schedule_feasible': route.schedule_feasible,
            'connection_feasibility': 'SCHEDULE_EVALUATED',
            'local_cost_included': False,
            'verified_itinerary': False,
            'booking_guaranteed': False,
            'legs': [{'mode': x.mode.value, 'origin_stop': x.origin_stop,
                      'destination_stop': x.destination_stop, 'service_id': x.service_id,
                      'fare_paise': x.fare_paise, 'availability': x.availability_status,
                      'data_mode': x.data_mode} for x in route.legs],
        })
    for item in candidates:
        output.append({
            'category': 'UNVERIFIED_CITY_CONNECTION',
            'intercity_fare_paise': item['intercity_fare_paise'],
            'elapsed_minutes': item['elapsed_minutes'],
            'schedule_feasible': False,
            'connection_feasibility': 'UNVERIFIED',
            'local_cost_included': False,
            'verified_itinerary': False,
            'booking_guaranteed': False,
            'legs': [{k: leg[k] for k in ('mode', 'origin_stop', 'destination_stop',
                     'service_id', 'fare_paise', 'availability', 'data_mode')}
                     for leg in item['legs']],
        })
    if priority == 'FASTEST':
        output.sort(key=lambda x: (x['elapsed_minutes'], x['intercity_fare_paise']))
    else:
        output.sort(key=lambda x: (x['intercity_fare_paise'], x['elapsed_minutes']))
    return tuple(output[:limit])
