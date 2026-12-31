"""Bound reviewed city/mode edges BEFORE live provider planning.

Uses the existing deterministic candidate-discovery engine; not a new router.
Static nationwide graph evidence cannot create prices, stops or live queries.
"""
from dataclasses import dataclass
from routewise.candidate_discovery import discover_candidate_network
from routewise.journey_preferences import TravelPreferences


@dataclass(frozen=True)
class ReviewedShortlist:
    edges: tuple
    truncated: bool


def shortlist_reviewed_edges(edges, origin, destination, preferences=None):
    prefs = preferences or TravelPreferences()
    found = discover_candidate_network(
        tuple(edges), origin, destination, optimize=prefs.priority,
        max_legs=prefs.max_transfers + 1,
        max_expansions=5000, max_paths=10, max_candidates=30,
        allowed_modes=tuple(m.value for m in prefs.allowed_modes),
    )
    return ReviewedShortlist(tuple(found.edges), bool(found.truncated))
