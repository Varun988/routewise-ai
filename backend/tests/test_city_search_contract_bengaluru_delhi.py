"""Synthetic Bengaluru to Delhi graph and query-planner contract."""
from datetime import date
from routewise.graph_discovery import NetworkEdge, discover_paths
from routewise.provider_query_planner import plan_provider_queries

DAY = date(2027, 1, 5)

def network():
    return [
        NetworkEdge('Bengaluru', 'Delhi', 'TRAIN', 320000, 2400),
        NetworkEdge('Bengaluru', 'Delhi', 'FLIGHT', 550000, 180),
        NetworkEdge('Bengaluru', 'Delhi', 'BUS', 450000, 3000),
        NetworkEdge('Bengaluru', 'Mumbai', 'TRAIN', 120000, 1200),
        NetworkEdge('Mumbai', 'Delhi', 'FLIGHT', 150000, 180),
        NetworkEdge('Bengaluru', 'Hyderabad', 'BUS', 60000, 600),
        NetworkEdge('Hyderabad', 'Mumbai', 'TRAIN', 100000, 900),
        NetworkEdge('Mumbai', 'Delhi', 'TRAIN', 110000, 1200),
        NetworkEdge('Bengaluru', 'Vadodara', 'FLIGHT', 180000, 180),
        NetworkEdge('Vadodara', 'Delhi', 'TRAIN', 90000, 900),
    ]

def test_city_graph_discovers_paths():
    assert discover_paths(network(), 'Bengaluru', 'Delhi').paths

def test_provider_query_plan_is_bounded_and_deduplicated():
    paths = discover_paths(network(), 'Bengaluru', 'Delhi').paths
    plan = plan_provider_queries(paths, DAY)
    assert plan.queries
    assert len(plan.queries) <= plan.budget
    from datetime import timedelta
    assert all(q.journey_date == DAY for q in plan.queries if not q.tentative_date)
    assert all(DAY <= q.journey_date <= DAY + timedelta(days=1) for q in plan.queries)
    assert any(q.tentative_date for q in plan.queries)
    keys = [(q.mode, q.origin, q.destination, q.journey_date) for q in plan.queries]
    assert len(keys) == len(set(keys))
    assert {q.mode for q in plan.queries}.issubset({'TRAIN', 'BUS', 'FLIGHT'})
