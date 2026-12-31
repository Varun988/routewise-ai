from types import SimpleNamespace
import pytest
from routewise.multimodal_readiness import inspect

def cfg(edges, *, train=None, bus=None, flight=None):
    return SimpleNamespace(edges=edges, rail_search=train, bus_search=bus, flight_search=flight)

def edge(a,b,m):
    return SimpleNamespace(origin=a,destination=b,mode=m)

def fake(**kwargs):
    return ()

def test_mixed_mode_path_and_provider_coverage():
    c=cfg((edge('Bengaluru','Hyderabad','BUS'),edge('Hyderabad','Delhi','FLIGHT')),
          bus=fake,flight=fake)
    r=inspect(c,'Bengaluru','Delhi',allowed_modes=('BUS','FLIGHT'))
    assert r.reachable and len(r.graph_paths[0])==2
    assert r.missing_modes==() and r.unbound_modes==() and not r.live_verified

def test_missing_provider_is_not_live_verified():
    c=cfg((edge('Bengaluru','Hyderabad','BUS'),edge('Hyderabad','Delhi','FLIGHT')),bus=fake)
    r=inspect(c,'Bengaluru','Delhi',allowed_modes=('BUS','FLIGHT'))
    assert r.reachable and r.unbound_modes==('FLIGHT',) and not r.live_verified

def test_no_invented_direct_or_missing_graph_edge():
    c=cfg((edge('Bengaluru','Hyderabad','BUS'),),bus=fake)
    r=inspect(c,'Bengaluru','Delhi',allowed_modes=('BUS','FLIGHT'))
    assert not r.reachable and r.missing_modes==('FLIGHT',)

def test_max_transfers_and_cycle_guard():
    c=cfg((edge('A','B','BUS'),edge('B','A','BUS'),edge('B','D','FLIGHT')),bus=fake,flight=fake)
    assert not inspect(c,'A','D',max_transfers=0).reachable
    assert inspect(c,'A','D',max_transfers=1).reachable

def test_invalid_limits_fail_closed():
    c=cfg(())
    with pytest.raises(ValueError): inspect(c,'A','B',max_states=0)
    with pytest.raises(ValueError): inspect(c,'A','B',allowed_modes=('BUS','BOAT'))
