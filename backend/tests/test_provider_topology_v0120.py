from routewise.graph_discovery import NetworkEdge
from routewise.provider_topology_discovery import collect_topology_edges, TopologySourceError
import pytest


def e(a,b,mode='TRAIN'):
    return NetworkEdge(a,b,mode,100,60)


def test_source_off_by_default():
    def forbidden(*args):
        raise AssertionError('source should not run')
    r = collect_topology_edges([e('a','b')],origin='a',destination='z',source=forbidden)
    assert not r.source_attempted and len(r.edges)==1


def test_opt_in_augments_and_deduplicates():
    calls=[]
    def source(a,b,limit):
        calls.append((a,b,limit))
        return [e('a','b'), e('b','z','BUS')]
    r = collect_topology_edges([e('a','b')],origin='A',destination='Z',
                               source=source,enable_source=True,max_source_edges=5)
    assert calls == [('a','z',5)]
    assert len(r.edges)==2 and not r.source_failed


def test_bounded_generator_and_truncation():
    count=[]
    def source(*args):
        for n in range(1000):
            count.append(n)
            yield e('a',f'x{n}')
    r = collect_topology_edges([],origin='a',destination='z',source=source,
                               enable_source=True,max_source_edges=3)
    assert len(count)==4 and len(r.edges)==3 and r.truncated


def test_failure_discards_partial_source_data():
    def source(*args):
        yield e('b','z')
        raise RuntimeError('provider down')
    r = collect_topology_edges([e('a','b')],origin='a',destination='z',
                               source=source,enable_source=True)
    assert r.source_failed and len(r.edges)==1
    assert r.warnings == ('TOPOLOGY_SOURCE_FAILED',)


def test_invalid_source_record_fails_closed():
    r = collect_topology_edges([e('a','b')],origin='a',destination='z',
                               source=lambda *args:[e('b','z'), 'invalid'],enable_source=True)
    assert r.source_failed and len(r.edges)==1


def test_validation_and_missing_source():
    with pytest.raises(TopologySourceError):
        collect_topology_edges([],origin='a',destination='z',max_source_edges=-1)
    with pytest.raises(TopologySourceError):
        collect_topology_edges(['bad'],origin='a',destination='z')
    r = collect_topology_edges([],origin='a',destination='z',enable_source=True)
    assert r.warnings == ('TOPOLOGY_SOURCE_NOT_CONFIGURED',)
