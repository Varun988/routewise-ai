"""Fare highlights from already returned RouteWise options; no new provider calls."""


def highlight_options(routes, city_candidates):
    """Best ticket-only fares by group, retaining distinct confidence labels."""
    options = []
    for route in routes:
        options.append({
            'category': 'STRICT_ROUTE_PREVIEW',
            'intercity_fare_paise': sum(leg.fare_paise for leg in route.legs),
            'modes': [leg.mode.value for leg in route.legs],
            'stops': [{'origin': leg.origin_stop, 'destination': leg.destination_stop}
                      for leg in route.legs],
            'connection_feasibility': 'SCHEDULE_EVALUATED',
            'booking_guaranteed': False,
            'local_transport_cost_included': False,
        })
    for item in city_candidates:
        options.append({
            'category': 'UNVERIFIED_CITY_CONNECTION',
            'intercity_fare_paise': item['intercity_fare_paise'],
            'modes': [leg['mode'] for leg in item['legs']],
            'stops': [{'origin': leg['origin_stop'], 'destination': leg['destination_stop']}
                      for leg in item['legs']],
            'connection_feasibility': 'UNVERIFIED',
            'booking_guaranteed': False,
            'local_transport_cost_included': False,
        })
    def best(items):
        return min(items, key=lambda x: x['intercity_fare_paise']) if items else None
    direct = [x for x in options if len(x['modes']) == 1]
    connecting = [x for x in options if len(x['modes']) > 1]
    return {
        'cheapest_overall_ticket_preview': best(options),
        'cheapest_direct_ticket_preview': best(direct),
        'cheapest_connecting_ticket_preview': best(connecting),
        'scope': 'RETURNED_PROVIDER_INVENTORY_ONLY',
        'optimality_guaranteed': False,
        'local_transport_excluded': True,
    }
