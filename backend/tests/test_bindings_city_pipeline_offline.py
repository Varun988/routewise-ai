"""Binding-to-pipeline wiring only; no provider calls."""
from datetime import date
from types import SimpleNamespace
import routewise.multimodal_search_pipeline as pipeline
from routewise.live_provider_binding import LiveProviderBindings

def test_bindings_pass_guard_and_adapters_to_city_pipeline(monkeypatch):
    guard=object()
    rail=lambda **kwargs: ()
    bus=lambda **kwargs: ()
    flight=lambda **kwargs: ()
    bindings=LiveProviderBindings(guard,rail,bus,flight,False)
    seen=[]
    def fake_search(edges, **kwargs):
        seen.append((edges,kwargs))
        return SimpleNamespace(city_candidates=(),warnings=('NO_PROVIDER_QUERIES',))
    monkeypatch.setattr(pipeline,'search_multimodal_city_network',fake_search)
    edges=object();registry=object()
    result=bindings.search_city(edges,origin='Bengaluru',destination='Delhi',
                                journey_date=date(2027,1,5),registry=registry)
    assert result.warnings==('NO_PROVIDER_QUERIES',)
    assert len(seen)==1
    assert seen[0][0] is edges
    kwargs=seen[0][1]
    assert kwargs['guard'] is guard
    assert kwargs['rail_search'] is rail
    assert kwargs['bus_search'] is bus
    assert kwargs['flight_search'] is flight
    assert kwargs['registry'] is registry
    assert kwargs['allow_live_flights'] is False
