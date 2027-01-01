"""Offline checks for V2 settings and AbhiBus exact identity boundaries."""
from types import SimpleNamespace
from datetime import date
from routewise.location_pipeline_bridge import resolve_query_plan
from routewise.provider_query_planner import QueryPlan, ProviderQuery
from routewise.location_registry import LocationRegistry, Stop
from routewise.bus_identity_bridge import BusPointResolver, BusIdentityError


def _registry():
    return LocationRegistry('compat-test', (
        Stop('bus:BLR:ONE', 'Bengaluru', 'BUS', 'BLR_ONE', 'One'),
        Stop('bus:BLR:TWO', 'Bengaluru', 'BUS', 'BLR_TWO', 'Two'),
        Stop('bus:HYD:ONE', 'Hyderabad', 'BUS', 'HYD_ONE', 'One'),
    ))


def test_multi_terminal_uses_central_settings(monkeypatch):
    import routewise.core.config as config
    import routewise.location_pipeline_bridge as bridge
    registry = _registry()
    query = ProviderQuery('BUS', 'bengaluru', 'hyderabad', date(2027, 1, 5), False)
    plan = QueryPlan((query,), (), 0, False, 5)
    monkeypatch.setattr(config, 'get_settings', lambda: SimpleNamespace(routewise_multi_terminal_enabled=True))
    result = resolve_query_plan(plan, registry)
    assert len(result.plan.queries) == 2
    monkeypatch.setattr(config, 'get_settings', lambda: SimpleNamespace(routewise_multi_terminal_enabled=False))
    import pytest
    with pytest.raises(ValueError):
        resolve_query_plan(plan, registry)


def test_long_exact_abhibus_point_is_allowed_but_not_guessed():
    registry = _registry()
    full = 'Madiwala (' + ('exact address ' * 10).strip() + ')'
    assert 120 < len(full) <= 256
    resolver = BusPointResolver(registry, {('Bengaluru', full): 'bus:BLR:ONE'})
    assert resolver.resolve('bengaluru', full) == 'BLR_ONE'
    import pytest
    with pytest.raises(BusIdentityError):
        resolver.resolve('Bengaluru', 'Madiwala')
    with pytest.raises(BusIdentityError):
        resolver.resolve('Bengaluru', 'x' * 257)
