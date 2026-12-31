import pytest
from routewise.graph_discovery import NetworkEdge, GraphDiscoveryError
from routewise.candidate_discovery import discover_candidate_network


def e(a, b, mode='TRAIN', fare=100, duration=60):
    return NetworkEdge(a, b, mode, fare, duration)


def test_three_mode_chain_and_direct():
    edges = [e('Delhi','Jaipur'), e('Jaipur','Ahmedabad','BUS'),
             e('Ahmedabad','Mumbai','FLIGHT'), e('Delhi','Mumbai','FLIGHT',900)]
    r = discover_candidate_network(edges, 'DELHI', 'mumbai', max_paths=10)
    assert ('jaipur', 'ahmedabad') == r.cities
    assert any(tuple(x.mode for x in p.edges) == ('TRAIN','BUS','FLIGHT') for p in r.paths)
    assert any(len(p.edges) == 1 for p in r.paths)
    assert len(r.edges) == 4


def test_candidate_cap_preserves_complete_direct_path():
    edges = [e('a','b'), e('b','z'), e('a','z','FLIGHT',500)]
    r = discover_candidate_network(edges, 'a', 'z', max_candidates=0)
    assert r.truncated
    assert len(r.paths) == 1 and len(r.paths[0].edges) == 1
    assert r.cities == ()


def test_no_invented_edges_or_loops():
    edges = [e('a','b'), e('b','a'), e('c','z')]
    r = discover_candidate_network(edges, 'a','z')
    assert not r.paths and not r.edges


def test_modes_and_limits():
    edges = [e('a','b'), e('b','z','BUS'), e('a','z','FLIGHT')]
    r = discover_candidate_network(edges, 'a','z', allowed_modes=('TRAIN','BUS'))
    assert len(r.paths) == 1 and len(r.paths[0].edges) == 2
    assert not any(x.mode == 'FLIGHT' for x in r.edges)
    with pytest.raises(GraphDiscoveryError):
        discover_candidate_network(edges, 'a','z', max_candidates=-1)
    with pytest.raises(GraphDiscoveryError):
        discover_candidate_network(edges + ['bad'], 'a','z')


def test_expansion_budget_reports_truncation():
    edges = [e('a','b'), e('b','z'), e('a','c'), e('c','z')]
    r = discover_candidate_network(edges,'a','z',max_expansions=1)
    assert r.truncated
    assert r.expansions == 1


def test_input_not_mutated_and_deduped():
    edges = [e('a','b'), e('b','z'), e('a','b')]
    before = edges[:]
    r = discover_candidate_network(edges,'a','z')
    assert edges == before
    assert len(r.edges) == 2
