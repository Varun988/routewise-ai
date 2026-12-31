from datetime import date
import pytest
from routewise.location_registry import Stop, LocationRegistry, LocationResolutionError
from routewise.provider_query_planner import ProviderQuery
from routewise.transfer_feasibility import LocalTransfer


def registry():
    return LocationRegistry('2026-12-demo', [
        Stop('rail:NDLS', 'Delhi', 'TRAIN', 'NDLS', 'New Delhi Railway Station'),
        Stop('rail:DLI', 'Delhi', 'TRAIN', 'DLI', 'Old Delhi Railway Station'),
        Stop('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Delhi Airport'),
        Stop('air:BOM', 'Mumbai', 'FLIGHT', 'BOM', 'Mumbai Airport'),
        Stop('bus:DEL-1', 'Delhi', 'BUS', 'DEL-1', 'Example boarding point'),
    ], aliases={'new delhi': 'Delhi'}, transfers=[
        LocalTransfer('rail:NDLS', 'air:DEL', 75, 50000),
    ])


def test_city_alias_and_flight_query():
    r = registry()
    q = r.provider_query(ProviderQuery('FLIGHT', 'new delhi', 'Mumbai', date(2027, 1, 2), False))
    assert (q.origin, q.destination) == ('DEL', 'BOM')


def test_train_city_is_ambiguous():
    with pytest.raises(LocationResolutionError, match='Ambiguous'):
        registry().resolve_unique('Delhi', 'TRAIN')


def test_exact_train_stop():
    assert registry().resolve_unique('rail:NDLS', 'TRAIN').provider_code == 'NDLS'


def test_unknown_city_fails_closed():
    with pytest.raises(LocationResolutionError):
        registry().candidates('Atlantis', 'FLIGHT')


def test_wrong_mode_fails_closed():
    with pytest.raises(LocationResolutionError):
        registry().resolve_unique('air:DEL', 'TRAIN')


def test_transfer_is_explicit_and_directed():
    r = registry()
    assert r.transfer('rail:NDLS', 'air:DEL').duration_minutes == 75
    assert r.transfer('air:DEL', 'rail:NDLS') is None
    assert r.transfer('rail:DLI', 'air:DEL') is None


def test_cross_city_local_transfer_rejected():
    with pytest.raises(LocationResolutionError, match='Cross-city'):
        LocationRegistry('v1', [
            Stop('a', 'Delhi', 'FLIGHT', 'DEL', 'Delhi'),
            Stop('b', 'Mumbai', 'FLIGHT', 'BOM', 'Mumbai')],
            transfers=[LocalTransfer('a', 'b', 60, 100)])


def test_duplicate_ids_rejected():
    with pytest.raises(LocationResolutionError, match='Duplicate'):
        LocationRegistry('v1', [Stop('x', 'Delhi', 'TRAIN', 'NDLS', 'New Delhi'),
                                Stop('X', 'Delhi', 'TRAIN', 'DLI', 'Old Delhi')])


def test_duplicate_provider_codes_rejected():
    with pytest.raises(LocationResolutionError, match='Duplicate'):
        LocationRegistry('v1', [Stop('x', 'Delhi', 'TRAIN', 'NDLS', 'New Delhi'),
                                Stop('y', 'Delhi', 'TRAIN', 'NDLS', 'Duplicate')])
