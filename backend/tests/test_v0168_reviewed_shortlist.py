"""v0.16.8 bounded reviewed graph-to-provider integration tests."""
from datetime import date
from routewise.graph_discovery import NetworkEdge
from routewise.journey_preferences import TravelPreferences
from routewise.reviewed_shortlist_bridge import shortlist_reviewed_edges


def edge(a, b, mode):
    return NetworkEdge(a, b, mode, 100000, 120)


def test_direct_and_three_mode_candidates_are_shortlisted():
    network = [edge('A','D','FLIGHT'), edge('A','B','TRAIN'),
               edge('B','C','BUS'), edge('C','D','FLIGHT')]
    result = shortlist_reviewed_edges(network, 'A', 'D', TravelPreferences(max_transfers=2))
    assert any(e.mode == 'TRAIN' for e in result.edges)
    assert any(e.mode == 'BUS' for e in result.edges)
    assert any(e.mode == 'FLIGHT' for e in result.edges)


def test_disconnected_city_does_not_trigger_inventory_queries():
    result = shortlist_reviewed_edges([edge('A','B','TRAIN')], 'A', 'D')
    assert not result.edges
