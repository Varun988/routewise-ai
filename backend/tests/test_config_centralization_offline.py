"""Offline regression tests for newly centralized RouteWise flags."""
from routewise.core.config import RouteWiseSettings


def test_new_live_flags_default_off(monkeypatch):
    for key in ('ROUTEWISE_LIVE_BUS_ENABLED', 'ROUTEWISE_LIVE_ENABLED',
                'ROUTEWISE_DEV_SYNTHETIC_DEMO', 'ROUTEWISE_GRAPH_DB'):
        monkeypatch.delenv(key, raising=False)
    s = RouteWiseSettings(_env_file=None)
    assert s.routewise_live_bus_enabled is False
    assert s.routewise_live_enabled is False
    assert s.routewise_dev_synthetic_demo is False
    assert s.routewise_graph_db is None


def test_new_flags_parse_boolean(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_LIVE_BUS_ENABLED', 'true')
    monkeypatch.setenv('ROUTEWISE_LIVE_ENABLED', 'false')
    s = RouteWiseSettings(_env_file=None)
    assert s.routewise_live_bus_enabled is True
    assert s.routewise_live_enabled is False
