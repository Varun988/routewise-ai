"""Offline v2 provider coexistence: planned rail + bus + flight fixtures."""
from dataclasses import replace
from datetime import date

from routewise.planned_rail_adapter import make_planned_rail_search
from routewise.providers.cost_control import CreditLedger
from routewise.providers.rail_http import RailOperationProvider
from routewise.providers.request_planner import RequestPlanner
from test_api_three_mode_v0126 import config, call
from test_rail_compare_v079 import FakeRail


class AhmedabadRailFixture(FakeRail):
    """Synthetic NDLS-ADI response matching the three-mode journey dates."""
    def schedule(self, number):
        payload = super().schedule(number)
        data = payload['data']
        data['originCode'] = 'NDLS'
        data['destinationCode'] = 'ADI'
        data['stationCodes'] = ['NDLS', 'ADI']
        data['stations'] = [
            {'seq': 1, 'code': 'NDLS', 'name': 'NDLS',
             'arrival': None, 'arrivalMin': None, 'arrivalDayOffset': None,
             'departure': '06:00', 'departureMin': 360, 'dayOffset': 0,
             'distanceKm': 0},
            {'seq': 2, 'code': 'ADI', 'name': 'ADI',
             'arrival': '12:00', 'arrivalMin': 720, 'arrivalDayOffset': 0,
             'departure': None, 'departureMin': None, 'dayOffset': 0,
             'distanceKm': 100},
        ]
        return payload

    def availability(self, number, origin, destination, day, cls, quota):
        self.calls.append('availability')
        return {
            'success': True, 'trainNumber': number,
            'from': origin, 'to': destination,
            'class': cls, 'quota': quota,
            'date': '20-01-2027', '_cached': self.cached,
            'availability': [{'date': '2027-01-20',
                              'status': self.status, 'type': self.kind}],
        }


def _mixed_config(fake, limit=10):
    ledger = CreditLedger(
        max_calls_per_search=limit, max_credits_per_search=limit,
        max_calls_total=limit, max_credits_total=limit,
    )
    planner = RequestPlanner({'train': RailOperationProvider(fake)},
                             ledger, ttl_seconds=0)
    rail = make_planned_rail_search(
        planner, lambda: 'v0134-offline-rail',
        allowed_stations={'NDLS', 'ADI'}, travel_class='CC', quota='GN',
        max_candidates=1, allow_rac=False,
    )
    return replace(config(), rail_search=rail)


def test_planned_rail_bus_flight_reaches_v2_route():
    fake = AhmedabadRailFixture()
    response = call(_mixed_config(fake))
    assert response.status_code == 200, response.text
    routes = response.json()['routes']
    assert routes, response.json()
    route = routes[0]
    assert [leg['mode'] for leg in route['legs']] == ['TRAIN', 'BUS', 'FLIGHT']
    assert route['legs'][0]['origin_stop'] == 'rail:NDLS'
    assert route['legs'][0]['destination_stop'] == 'rail:ADI'
    assert route['legs'][0]['data_mode'] == 'RAIL_VALIDATED_UNVERIFIED'
    assert route['total_fare_paise'] == 595000
    assert len([t for t in route['local_transfers'] if t]) == 2
    assert response.json()['booking_guaranteed'] is False
    assert fake.calls.count('search') == 1
    assert fake.calls.count('schedule') == 1
    assert fake.calls.count('fare') == 1
    assert fake.calls.count('availability') == 1


def test_waitlisted_rail_blocks_three_mode_route():
    fake = AhmedabadRailFixture('GNWL271/WL140', 'WAITLIST')
    response = call(_mixed_config(fake))
    assert response.status_code == 200, response.text
    assert response.json()['routes'] == []


def test_rac_rail_blocks_three_mode_route():
    fake = AhmedabadRailFixture('RAC 5', 'RAC')
    response = call(_mixed_config(fake))
    assert response.status_code == 200, response.text
    assert response.json()['routes'] == []


def test_rail_budget_exhaustion_blocks_three_mode_route():
    fake = AhmedabadRailFixture()
    response = call(_mixed_config(fake, limit=2))
    assert response.status_code == 200, response.text
    assert response.json()['routes'] == []
    assert len(fake.calls) <= 2
    assert response.json()['complete'] is False
