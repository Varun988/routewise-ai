"""Regression checks for guarded v2 and explicit transfer feasibility."""
from datetime import date
import pytest
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, Stop
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.located_multimodal_pipeline import search_located_network
from routewise.bus_v2_binding import _query_city_mapping
from routewise.bus_identity_bridge import BusIdentityError


def _bus_registry():
    return LocationRegistry('v0132-bus-regression', (
        Stop('bus:DEL:ISBT', 'Delhi', 'BUS', 'ISBT Kasmeri Gate', 'ISBT Kasmeri Gate'),
        Stop('bus:JP:SINDHI', 'Jaipur', 'BUS', 'Sindhi Camp', 'Sindhi Camp'),
    ))


def test_exact_bus_query_identities_are_registered():
    mapping = _query_city_mapping(_bus_registry(), {
        ('Delhi', 'ISBT Kasmeri Gate'): 'bus:DEL:ISBT',
        ('Jaipur', 'Sindhi Camp'): 'bus:JP:SINDHI',
    })
    assert mapping['isbt kasmeri gate'] == 'Delhi'
    assert mapping['bus:del:isbt'] == 'Delhi'
    assert mapping['sindhi camp'] == 'Jaipur'
    assert mapping['bus:jp:sindhi'] == 'Jaipur'


def test_duplicate_bus_provider_code_rejected_by_registry():
    # The registry itself prohibits duplicate (mode, provider_code) pairs.
    # The identity bridge cannot receive such a registry.
    from routewise.location_registry import LocationResolutionError
    with pytest.raises(LocationResolutionError, match='Duplicate mode/provider code'):
        LocationRegistry('v0132-ambiguous', (
            Stop('bus:DEL:1', 'Delhi', 'BUS', 'Shared Point', 'Shared Point'),
            Stop('bus:JP:1', 'Jaipur', 'BUS', 'Shared Point', 'Shared Point'),
        ))


def _search(adapter):
    return search_located_network(
        (NetworkEdge('Delhi', 'Jaipur', 'BUS', 50000, 360),),
        registry=_bus_registry(), origin='Delhi', destination='Jaipur',
        journey_date=date(2027, 1, 20),
        guard=ProviderGuard({'bus': GuardPolicy()}, enabled=True),
        bus_search=adapter,
    )


def test_failed_provider_is_not_complete():
    def fail(**kwargs):
        raise RuntimeError('fixture failure, never a real provider')
    result = _search(fail)
    assert result.execution.failed >= 1
    assert result.complete is False
    assert 'PROVIDER_QUERY_FAILED' in result.warnings


def test_unavailable_provider_is_not_complete():
    result = _search(None)
    assert any(o.status == 'PROVIDER_UNAVAILABLE' for o in result.execution.outcomes)
    assert result.complete is False
    assert 'PROVIDER_UNAVAILABLE' in result.warnings


def test_empty_provider_inventory_is_not_a_provider_failure():
    result = _search(lambda **kwargs: ())
    assert result.execution.failed == 0
    assert any(o.status == 'OK' for o in result.execution.outcomes)
    assert 'PROVIDER_QUERY_FAILED' not in result.warnings
