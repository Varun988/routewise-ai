"""End-to-end v2 three-mode feasibility and cheapest-route integration tests.

Uses the existing synthetic three-mode fixture; no real provider calls.
"""
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, Stop
from test_api_three_mode_v0126 import config, call, at


def _shift_bus(cfg, hour, minute=0):
    original = cfg.bus_search
    def adjusted(*, origin, destination, journey_date):
        records = tuple(original(origin=origin, destination=destination,
                                 journey_date=journey_date))
        return tuple(replace(item, departure=at(20, hour, minute)) for item in records)
    return replace(cfg, bus_search=adjusted)


def _direct_alternative(fare_paise):
    cfg = config()
    registry = LocationRegistry(
        'v0133-multimodal-ranking',
        cfg.registry.stops + (
            Stop('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Delhi Airport'),
        ),
        transfers=cfg.registry.transfers,
    )
    edges = cfg.edges + (
        NetworkEdge('Delhi', 'Bengaluru', 'FLIGHT', fare_paise, 240),
    )
    original_flight = cfg.flight_search
    def flight(*, origin, destination, journey_date):
        records = tuple(original_flight(origin=origin, destination=destination,
                                        journey_date=journey_date))
        if origin == 'DEL' and destination == 'BLR':
            return tuple(replace(item, service_id='DIRECT_DEL_BLR',
                                 origin_stop='DEL', destination_stop='BLR',
                                 departure=at(20, 8), arrival=at(20, 12),
                                 fare_paise=fare_paise) for item in records)
        return records
    return replace(cfg, registry=registry, edges=edges, flight_search=flight)


def test_three_mode_api_prices_explicit_transfers():
    response = call(config())
    assert response.status_code == 200, response.text
    routes = response.json()['routes']
    assert routes
    route = routes[0]
    assert [leg['mode'] for leg in route['legs']] == ['TRAIN', 'BUS', 'FLIGHT']
    assert route['total_fare_paise'] == 565000
    transfers = [t for t in route['local_transfers'] if t]
    assert len(transfers) == 2
    assert route['legs'][0]['destination_stop'] == 'rail:ADI'
    assert route['legs'][1]['origin_stop'] == 'bus:AMD:PALDI'
    assert route['legs'][1]['destination_stop'] == 'bus:BOM:BORIVALI'
    assert route['legs'][2]['origin_stop'] == 'air:BOM'


def test_feasible_connection_is_not_rejected_by_arbitrary_hour_gap():
    # Existing explicit Ahmedabad transfer takes 30 minutes.
    # 14:00 bus departure after 12:00 train arrival is comfortably feasible.
    response = call(_shift_bus(config(), 14))
    assert response.status_code == 200, response.text
    assert any(len(route['legs']) == 3 for route in response.json()['routes'])


def test_connection_before_local_transfer_completes_is_rejected():
    # Train arrives at 12:00; transfer takes 30 minutes.
    response = call(_shift_bus(config(), 12, 20))
    assert response.status_code == 200, response.text
    assert response.json()['routes'] == []


def test_cheapest_multimodal_beats_expensive_direct_flight():
    response = call(_direct_alternative(700000))
    assert response.status_code == 200, response.text
    routes = response.json()['routes']
    assert routes, response.json()
    assert [leg['mode'] for leg in routes[0]['legs']] == ['TRAIN', 'BUS', 'FLIGHT']
    assert routes[0]['total_fare_paise'] == 565000
    assert any(len(route['legs']) == 1 and route['total_fare_paise'] == 700000
               for route in routes)


def test_cheaper_direct_flight_beats_multimodal():
    response = call(_direct_alternative(400000))
    assert response.status_code == 200, response.text
    routes = response.json()['routes']
    assert routes, response.json()
    assert [leg['mode'] for leg in routes[0]['legs']] == ['FLIGHT']
    assert routes[0]['total_fare_paise'] == 400000
    assert any(len(route['legs']) == 3 and route['total_fare_paise'] == 565000
               for route in routes)
