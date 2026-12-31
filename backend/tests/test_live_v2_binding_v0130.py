from dataclasses import replace
import pytest
from routewise.api.v2 import V2Config
from routewise.api.v2_config import load_v2_config
from routewise.live_v2_binding import with_live_provider_adapters
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.location_registry import LocationRegistry, Stop


def config():
    registry=LocationRegistry('test', [Stop('air:DEL','Delhi','FLIGHT','DEL','Delhi Airport'),
                                      Stop('air:BOM','Mumbai','FLIGHT','BOM','Mumbai Airport')])
    return V2Config((), registry, ProviderGuard({'kiwi':GuardPolicy()}, enabled=False))


def test_live_binding_opt_in_and_budget():
    base=config()
    bound=with_live_provider_adapters(base, enable_kiwi=True)
    assert base.guard.enabled is False
    assert base.allow_live_flights is False
    assert bound.guard.enabled is True
    assert bound.allow_live_flights is True
    assert bound.max_queries==6 and bound.max_executions==6
    assert bound.guard.policies['kiwi'].max_calls_per_session==6


def test_bus_requires_exact_mapping():
    with pytest.raises(ValueError, match='Curated'):
        with_live_provider_adapters(config(), bus_search=lambda **kwargs: ())


def test_invalid_adapter_rejected():
    with pytest.raises(ValueError, match='callable'):
        with_live_provider_adapters(config(), rail_search='not callable')
