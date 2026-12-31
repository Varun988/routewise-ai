"""No-network smoke checks for opt-in live binding."""
import os
from fastapi import FastAPI
from routewise.api.live_startup import configure_live_v2

def test_disabled_by_default(monkeypatch):
    for key in ('ROUTEWISE_LIVE_RAIL_ENABLED', 'ROUTEWISE_LIVE_FLIGHT_ENABLED',
                'ROUTEWISE_ENABLE_KIWI', 'ROUTEWISE_REVIEWED_BUS_CONFIG'):
        monkeypatch.delenv(key, raising=False)
    app = FastAPI()
    assert configure_live_v2(app) is False

def test_no_provider_calls_on_import(monkeypatch):
    for key in ('ROUTEWISE_LIVE_RAIL_ENABLED', 'ROUTEWISE_LIVE_FLIGHT_ENABLED',
                'ROUTEWISE_ENABLE_KIWI', 'ROUTEWISE_REVIEWED_BUS_CONFIG'):
        monkeypatch.delenv(key, raising=False)
    from routewise.api.main import app
    assert configure_live_v2(app) is False
