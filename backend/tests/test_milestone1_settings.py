import pytest
from pydantic import ValidationError
from routewise.core.config import RouteWiseSettings

def test_defaults(monkeypatch):
    for name in ('ROUTEWISE_LIVE_RAIL_ENABLED','ROUTEWISE_LIVE_FLIGHT_ENABLED','ROUTEWISE_GROQ_ENABLED'):
        monkeypatch.delenv(name, raising=False)
    s=RouteWiseSettings(_env_file=None)
    assert not s.routewise_live_rail_enabled and not s.routewise_groq_enabled
    assert s.routewise_live_max_queries == 6

def test_invalid_budget(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_LIVE_MAX_QUERIES','1000')
    with pytest.raises(ValidationError): RouteWiseSettings(_env_file=None)

def test_override(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_LIVE_MAX_QUERIES','4')
    assert RouteWiseSettings(_env_file=None).routewise_live_max_queries == 4
