"""Explicit, read-only provider binding for the city search pipeline.

Construction does not call APIs. Actual searches still require caller-supplied
reviewed graph, registry, persistent ledger, and explicit live opt-in.
"""
from dataclasses import dataclass
from .live_guard_factory import make_persistent_live_guard
from .live_quote_adapters import make_curated_bus_search, make_planned_rail_search

@dataclass(frozen=True)
class LiveProviderBindings:
    guard: object
    rail_search: object
    bus_search: object
    flight_search: object
    allow_live_flights: bool

    def search_kwargs(self):
        return dict(guard=self.guard, rail_search=self.rail_search,
                    bus_search=self.bus_search, flight_search=self.flight_search,
                    allow_live_flights=self.allow_live_flights)

    def search_city(self, edges, *, origin, destination, journey_date, registry,
                    preferences=None, max_paths=10, max_queries=20,
                    max_executions=20, max_results=10):
        """Execute the existing guarded city pipeline with explicit bindings."""
        from .multimodal_search_pipeline import search_multimodal_city_network
        return search_multimodal_city_network(
            edges, origin=origin, destination=destination,
            journey_date=journey_date, registry=registry,
            preferences=preferences, max_paths=max_paths,
            max_queries=max_queries, max_executions=max_executions,
            max_results=max_results, **self.search_kwargs())


def configure_live_provider_bindings(*, ledger_path, search_id, enabled=False,
                                     rail_planner=None, bus_selections=None,
                                     flight_search=None, allow_live_flights=False,
                                     rail_class='CC', rail_quota='GN'):
    """Fail closed on incomplete configuration; do not execute any provider."""
    guard=make_persistent_live_guard(ledger_path=ledger_path,
                                     search_id=search_id,enabled=enabled)
    if type(allow_live_flights) is not bool:
        raise ValueError('Boolean flight opt-in required')
    if flight_search is not None and not callable(flight_search):
        raise ValueError('Flight search must be callable')
    if allow_live_flights and flight_search is None:
        raise ValueError('Explicit flight adapter required')
    if bus_selections is not None and not isinstance(bus_selections,dict):
        raise ValueError('Curated bus selections must be a dict')
    rail=(make_planned_rail_search(rail_planner,travel_class=rail_class,
                                  quota=rail_quota,max_candidates=1)
          if rail_planner is not None else None)
    bus=(make_curated_bus_search(bus_selections,max_quotes=2)
         if bus_selections is not None else None)
    return LiveProviderBindings(guard,rail,bus,flight_search,allow_live_flights)
