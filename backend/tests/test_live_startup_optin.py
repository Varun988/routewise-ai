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
    """A fresh interpreter must import the app with live providers opted out.

    Never call configure_live_v2 a second time on the module-global app:
    doing so correctly raises if the app already has a provider binding.
    """
    import subprocess
    import sys

    # Explicit environment values override backend/.env and avoid cached settings.
    for key in ('ROUTEWISE_LIVE_RAIL_ENABLED', 'ROUTEWISE_LIVE_FLIGHT_ENABLED',
                'ROUTEWISE_ENABLE_KIWI', 'ROUTEWISE_DYNAMIC_BUS_ENABLED'):
        monkeypatch.setenv(key, 'false')
    monkeypatch.setenv('ROUTEWISE_REVIEWED_BUS_CONFIG', '')
    script = r"""
import socket
import subprocess
import urllib.request

def forbidden(*args, **kwargs):
    raise AssertionError('Unexpected external provider call during import')

socket.socket.connect = forbidden
subprocess.run = forbidden
urllib.request.urlopen = forbidden
from routewise.api.main import app
assert app is not None
"""
    completed = subprocess.run([sys.executable, '-c', script],
                               capture_output=True, text=True, timeout=30)
    assert completed.returncode == 0, (completed.stdout + '\n' + completed.stderr)[-3000:]
