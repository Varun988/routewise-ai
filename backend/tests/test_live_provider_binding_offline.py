"""Binding construction only; no external calls."""
import pytest
from routewise.live_provider_binding import configure_live_provider_bindings

class Planner:
    def execute(self,*args,**kwargs):
        raise AssertionError('Should not execute during binding')

def test_live_binding_requires_optin(tmp_path,monkeypatch):
    db=tmp_path/'ledger.sqlite';db.touch()
    monkeypatch.delenv('ROUTEWISE_LIVE_ENABLED',raising=False)
    with pytest.raises(ValueError):
        configure_live_provider_bindings(ledger_path=db,search_id='test',enabled=True)

def test_configured_adapters_are_lazy_and_guarded(tmp_path,monkeypatch):
    db=tmp_path/'ledger.sqlite';db.touch()
    monkeypatch.setenv('ROUTEWISE_LIVE_ENABLED','1')
    calls=[]
    def flight(*args,**kwargs):
        calls.append('flight')
        raise AssertionError('No calls expected')
    result=configure_live_provider_bindings(ledger_path=db,search_id='test',
        enabled=True,rail_planner=Planner(),bus_selections={},
        flight_search=flight,allow_live_flights=True)
    kwargs=result.search_kwargs()
    assert kwargs['guard'].persistent_ledger is not None
    assert callable(kwargs['rail_search'])
    assert callable(kwargs['bus_search'])
    assert kwargs['flight_search'] is flight
    assert kwargs['allow_live_flights'] is True
    assert calls==[]

def test_missing_flight_adapter_fails_closed(tmp_path,monkeypatch):
    db=tmp_path/'ledger.sqlite';db.touch()
    monkeypatch.setenv('ROUTEWISE_LIVE_ENABLED','1')
    with pytest.raises(ValueError,match='flight adapter'):
        configure_live_provider_bindings(ledger_path=db,search_id='test',
            enabled=True,allow_live_flights=True)
