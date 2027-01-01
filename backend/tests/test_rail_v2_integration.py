"""Offline railway integration through the existing v2 API."""

from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routewise.api.v2 import router, V2Config
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, Stop
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.live_v2_binding import with_live_provider_adapters
from routewise.planned_rail_adapter import make_planned_rail_search

from test_rail_compare_v079 import FakeRail, setup


TRAVEL_DATE = date(2026, 11, 21)


def make_app(fake):
    registry = LocationRegistry(
        "rail-v2-offline-test",
        (
            Stop(
                "rail:NKE",
                "Narkatiaganj",
                "TRAIN",
                "NKE",
                "NKE",
            ),
            Stop(
                "rail:ANVT",
                "Anand Vihar",
                "TRAIN",
                "ANVT",
                "ANVT",
            ),
        ),
    )

    edges = (
        NetworkEdge(
            "Narkatiaganj",
            "Anand Vihar",
            "TRAIN",
            130000,
            360,
        ),
    )

    base = V2Config(
        edges,
        registry,
        ProviderGuard(
            {"rail": GuardPolicy()},
            enabled=False,
        ),
    )

    planner = setup(fake, limit=10)

    rail_search = make_planned_rail_search(
        planner,
        lambda: "rail-v2-offline",
        allowed_stations={"NKE", "ANVT"},
        travel_class="CC",
        quota="GN",
        max_candidates=1,
        allow_rac=False,
    )

    config = with_live_provider_adapters(
        base,
        rail_search=rail_search,
        max_calls_per_window=1,
        max_calls_per_session=1,
    )

    app = FastAPI()
    app.include_router(router)
    app.state.routewise_v2 = config

    return app, config


def search(app):
    return TestClient(app).post(
        "/api/v1/search-v2",
        json={
            "origin": "Narkatiaganj",
            "destination": "Anand Vihar",
            "departure_date": TRAVEL_DATE.isoformat(),
            "priority": "CHEAPEST",
            "max_transfers": 0,
            "max_results": 3,
        },
    )


def test_confirmed_train_reaches_v2():
    fake = FakeRail()

    app, config = make_app(fake)

    response = search(app)

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["returned_count"] >= 1

    legs = [
        leg
        for route in data["routes"]
        for leg in route["legs"]
        if leg["mode"] == "TRAIN"
    ]

    assert legs

    leg = legs[0]

    assert leg["origin_stop"] == "rail:NKE"
    assert leg["destination_stop"] == "rail:ANVT"

    assert leg["fare_paise"] == 130000
    assert leg["data_mode"] == "RAIL_VALIDATED_UNVERIFIED"

    assert config.guard.total["rail"] == 1

    assert fake.calls.count("search") == 1
    assert fake.calls.count("schedule") == 1
    assert fake.calls.count("fare") == 1
    assert fake.calls.count("availability") == 1


def test_waitlisted_train_not_returned():
    fake = FakeRail(
        status="GNWL271/WL140",
        kind="WAITLIST",
    )

    app, config = make_app(fake)

    response = search(app)

    assert response.status_code == 200

    data = response.json()

    assert data["returned_count"] == 0
    assert any(row.get('availability_category') == 'WAITLIST'
               and row.get('availability_exclusion') == 'WAITLIST'
               for row in data['rail_discovery'] if row['kind'] == 'TRAIN')
    assert data['search_coverage']['failed_queries'] == 0
    assert data['provider_coverage']['outcome_counts'] == {'NO_ELIGIBLE_INVENTORY': 1}
    assert config.guard.total["rail"] == 1


def test_rac_train_not_returned():
    fake = FakeRail(
        status="RAC 5",
        kind="RAC",
    )

    app, config = make_app(fake)

    response = search(app)

    assert response.status_code == 200

    data = response.json()

    assert data["returned_count"] == 0
    assert data['search_coverage']['failed_queries'] == 0
    assert data['provider_coverage']['outcome_counts'] == {'NO_ELIGIBLE_INVENTORY': 1}
    assert any(r.get('availability_exclusion') == 'RAC_NOT_ALLOWED'
               for r in data['rail_discovery'] if r['kind'] == 'TRAIN')
    assert config.guard.total["rail"] == 1


# ROUTEWISE_V2_REQUEST_SCOPED_RAC_2027

def test_rac_request_opt_in_reaches_v2():
    fake = FakeRail(status='RAC 5', kind='RAC')
    app, _ = make_app(fake)
    response = TestClient(app).post('/api/v1/search-v2', json={
        'origin': 'Narkatiaganj', 'destination': 'Anand Vihar',
        'departure_date': TRAVEL_DATE.isoformat(), 'max_transfers': 0,
        'allow_rac': True})
    assert response.status_code == 200, response.text
    assert any(leg['availability'] == 'RAC'
               for route in response.json()['routes'] for leg in route['legs'])


def test_waitlist_excluded_even_with_rac_opt_in():
    fake = FakeRail(status='GNWL271/WL140', kind='WAITLIST')
    app, _ = make_app(fake)
    response = TestClient(app).post('/api/v1/search-v2', json={
        'origin': 'Narkatiaganj', 'destination': 'Anand Vihar',
        'departure_date': TRAVEL_DATE.isoformat(), 'max_transfers': 0,
        'allow_rac': True})
    assert response.status_code == 200, response.text
    assert response.json()['routes'] == []


def test_rac_request_scope_does_not_leak():
    from routewise.provider_adapters import effective_rail_rac
    fake = FakeRail(status='RAC 5', kind='RAC')
    app, _ = make_app(fake)
    response = TestClient(app).post('/api/v1/search-v2', json={
        'origin': 'Narkatiaganj', 'destination': 'Anand Vihar',
        'departure_date': TRAVEL_DATE.isoformat(), 'max_transfers': 0,
        'allow_rac': True})
    assert response.status_code == 200, response.text
    assert effective_rail_rac(False) is False


def test_cached_availability_not_returned():
    fake = FakeRail(cached=True)

    app, config = make_app(fake)

    response = search(app)

    assert response.status_code == 200

    data = response.json()

    assert data["returned_count"] == 0
    assert config.guard.total["rail"] == 1
