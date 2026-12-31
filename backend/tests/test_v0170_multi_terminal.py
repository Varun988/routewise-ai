"""v0.17.0: bounded reviewed terminal resolution tests."""
from datetime import date
import pytest
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.provider_query_planner import plan_provider_queries
from routewise.location_registry import LocationRegistry, LocationResolutionError, Stop
from routewise.multi_terminal_resolution import expand_reviewed_terminal_queries


def test_two_reviewed_origins_expand_without_inventing_codes():
    registry = LocationRegistry('multi-terminal-test',(
        Stop('rail:SBC','Bengaluru','TRAIN','SBC','Bangalore City'),
        Stop('rail:YPR','Bengaluru','TRAIN','YPR','Yesvantpur'),
        Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi'),
    ),aliases={'Bangalore':'Bengaluru'})
    paths = discover_paths([NetworkEdge('Bengaluru','Delhi','TRAIN',100000,120)],
                           'Bengaluru','Delhi').paths
    plan = plan_provider_queries(paths, date(2027,1,5))
    result = expand_reviewed_terminal_queries(plan,registry)
    assert {q.origin for q in result.plan.queries} == {'SBC','YPR'}
    assert {q.destination for q in result.plan.queries} == {'NDLS'}
    assert len(result.plan.queries) <= plan.budget
    assert registry.city('Bangalore') == 'bengaluru'


def test_third_terminal_fails_closed():
    registry = LocationRegistry('three-terminal-test',(
        Stop('rail:SBC','Bengaluru','TRAIN','SBC','City'),
        Stop('rail:YPR','Bengaluru','TRAIN','YPR','Yesvantpur'),
        Stop('rail:BNC','Bengaluru','TRAIN','BNC','Cantonment'),
        Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi'),
    ))
    paths = discover_paths([NetworkEdge('Bengaluru','Delhi','TRAIN',100000,120)],
                           'Bengaluru','Delhi').paths
    plan = plan_provider_queries(paths,date(2027,1,5))
    with pytest.raises(LocationResolutionError):
        expand_reviewed_terminal_queries(plan,registry)
