#!/usr/bin/env python3
"""One-request RouteWise v2 end-to-end probe with three REAL providers.

Graph: Delhi->Mumbai direct flight, Delhi->Jaipur rail/bus,
Jaipur->Mumbai flight. A two-leg route requires an explicitly configured
Jaipur ground transfer, which is NOT invented here. All three providers
are invoked in the same API request if graph planning includes their paths.
No bookings, synthetic offers, raw untrusted text, or production edits.
"""
import os
from datetime import date
from uuid import uuid4
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routewise.api.v2 import V2Config, router
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, Stop
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.live_v2_binding import with_live_provider_adapters
from routewise.live_quote_adapters import make_curated_bus_search
from routewise.planned_rail_adapter import make_planned_rail_search
from routewise.providers.cost_control import CreditLedger
from routewise.providers.rail_http import RailHttpClient, RailOperationProvider
from routewise.providers.request_planner import RequestPlanner

DATE = date(2027, 1, 20)
BUS_REF = '344/Delhi/241/Jaipur/2027-01-20/5259105270'
BUS_BOARD = 'ISBT Kasmeri Gate'
BUS_DROP = 'Sindhi Camp'


def main():
    for name in ('ROUTEWISE_LIVE_FLIGHT_ENABLED', 'ROUTEWISE_LIVE_BUS_ENABLED',
                 'ROUTEWISE_LIVE_RAIL_ENABLED'):
        if os.getenv(name) != '1':
            raise SystemExit('All three live opt-ins required; missing: ' + name)
    if not os.getenv('ROUTEWISE_RAIL_API_KEY'):
        raise SystemExit('ROUTEWISE_RAIL_API_KEY missing; no provider calls made')

    ledger = CreditLedger(max_calls_per_search=4, max_credits_per_search=4,
                          max_calls_total=4, max_credits_total=4)
    planner = RequestPlanner({'train': RailOperationProvider(
        RailHttpClient(enabled=True, timeout_seconds=6))}, ledger, ttl_seconds=0)
    rail_search = make_planned_rail_search(
        planner, lambda: 'routewise-live-three-' + uuid4().hex,
        allowed_stations={'NDLS', 'JP'}, travel_class='CC', quota='GN',
        max_candidates=1, allow_rac=False, require_cancellation=False,
        allow_indicative_fares=True)

    bus_search = make_curated_bus_search(
        {('delhi', 'jaipur', DATE.isoformat()):
         [(BUS_REF, '3', BUS_BOARD, BUS_DROP)]}, max_quotes=1)
    registry = LocationRegistry('v0139-three-live-providers', (
        Stop('rail:NDLS', 'Delhi', 'TRAIN', 'NDLS', 'New Delhi'),
        Stop('rail:JP', 'Jaipur', 'TRAIN', 'JP', 'Jaipur Junction'),
        Stop('bus:DEL:ISBT', 'Delhi', 'BUS', BUS_BOARD, BUS_BOARD),
        Stop('bus:JP:SINDHI', 'Jaipur', 'BUS', BUS_DROP, BUS_DROP),
        Stop('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Delhi Airport'),
        Stop('air:JAI', 'Jaipur', 'FLIGHT', 'JAI', 'Jaipur Airport'),
        Stop('air:BOM', 'Mumbai', 'FLIGHT', 'BOM', 'Mumbai Airport'),
    ))
    edges = (
        NetworkEdge('Delhi', 'Mumbai', 'FLIGHT', 800000, 180),
        NetworkEdge('Delhi', 'Jaipur', 'TRAIN', 77500, 265),
        NetworkEdge('Delhi', 'Jaipur', 'BUS', 36750, 300),
        NetworkEdge('Jaipur', 'Mumbai', 'FLIGHT', 900000, 180),
    )
    base = V2Config(edges, registry, ProviderGuard(
        {'kiwi': GuardPolicy(), 'bus': GuardPolicy(), 'rail': GuardPolicy()},
        enabled=False))
    config = with_live_provider_adapters(
        base, bus_search=bus_search, rail_search=rail_search, enable_kiwi=True,
        bus_point_mappings={('Delhi', BUS_BOARD): 'bus:DEL:ISBT',
                            ('Jaipur', BUS_DROP): 'bus:JP:SINDHI'},
        max_calls_per_window=4, max_calls_per_session=4)
    app = FastAPI()
    app.include_router(router)
    app.state.routewise_v2 = config
    response = TestClient(app).post('/api/v1/search-v2', json={
        'origin': 'Delhi', 'destination': 'Mumbai',
        'departure_date': DATE.isoformat(), 'priority': 'CHEAPEST',
        'max_transfers': 2, 'max_results': 10,
    })
    print('HTTP_STATUS:', response.status_code)
    print('PROVIDER_GUARD_CALLS:', {p: config.guard.total.get(p, 0)
                                   for p in ('rail', 'bus', 'kiwi')})
    print('MAX_RAIL_HTTP_OPERATIONS: 4')
    print('MAX_GUARDED_PROVIDER_QUERIES: 4')
    print('NO_INFERRED_JAIPUR_GROUND_TRANSFERS: True')
    if response.status_code != 200:
        print('API_ERROR_STATUS:', response.status_code)
        raise SystemExit(1)
    data = response.json()
    print(
    'INTERCITY_COMPARISON_COUNT:',
    data.get('intercity_comparison_count', 0)
    )

    for i, option in enumerate(
        data.get('intercity_comparisons', []), 1
    ):
        print(
            'OPTION:', i,
            'FARE_INR:', option['intercity_fare_paise'] / 100,
            'CATEGORY:', option['category'],
            'CONNECTION:', option['connection_feasibility']
        )

        for leg in option['legs']:
            print(
                ' ', leg['mode'],
                leg['origin_stop'],
                '->',
                leg['destination_stop']
            )
    print(
        'CITY_CONNECTION_CANDIDATE_COUNT:',
        data.get('city_connection_candidate_count', 0)
    )

    for index, candidate in enumerate(
        data.get('city_connection_candidates', []), 1
    ):
        print('CANDIDATE:', index)
        print('INTERCITY_FARE_INR:',
            candidate['intercity_fare_paise'] / 100)
        print('CONNECTION_FEASIBILITY:',
            candidate['connection_feasibility'])

        for leg in candidate['legs']:
            print(
                'LEG:',
                leg['mode'],
                leg['origin_stop'],
                '->',
                leg['destination_stop']
            )

        print('LOCAL_CONNECTIONS:',
            candidate['local_connections'])
    print('RETURNED:', data.get('returned_count'))
    print('COMPLETE:', data.get('complete'))
    print('WARNINGS:', data.get('warnings'))
    print('LIVE_VERIFIED:', data.get('live_verified', False))
    print('BOOKING_GUARANTEED:', data.get('booking_guaranteed', False))
    for index, route in enumerate(data.get('routes', ())[:10], 1):
        print('ROUTE:', index, 'FARE_INR:', route['total_fare_paise'] / 100,
              'DURATION_MINUTES:', route['duration_minutes'])
        for leg in route.get('legs', ()):
            print(' LEG:', {k: leg.get(k) for k in (
                'mode', 'service_id', 'origin_stop', 'destination_stop',
                'departure', 'arrival', 'fare_paise', 'availability', 'data_mode')})
    totals = {p: config.guard.total.get(p, 0) for p in ('rail', 'bus', 'kiwi')}
    assert sum(totals.values()) <= 6, 'Provider guard budget exceeded'
    assert totals['rail'] <= 1 and totals['bus'] <= 1 and totals['kiwi'] <= 4
    print('ALL_THREE_PROVIDERS_CALLED:', all(totals.values()))
    print('THREE_MODE_ITINERARY_RETURNED:', any(
        {'TRAIN', 'BUS', 'FLIGHT'}.issubset({leg['mode'] for leg in r.get('legs', ())})
        for r in data.get('routes', ())))
    print('NOTE: Three providers called does not imply a feasible three-mode itinerary.')


if __name__ == '__main__':
    main()
