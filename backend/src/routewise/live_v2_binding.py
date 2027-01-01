"""Explicit opt-in live v2 binding. Never parses untrusted provider text."""
from routewise.core.config import get_settings
from dataclasses import replace
from routewise.api.v2 import V2Config
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.bus_v2_binding import with_validated_bus_search


def with_live_provider_adapters(config, *, flight_search=None, bus_search=None,
                                rail_search=None, bus_point_mappings=None,
                                enable_kiwi=False, max_calls_per_window=3,
                                max_calls_per_session=6, persistent_ledger=None,
                                persistent_providers=None, inventory_cache=None):
    """Return a NEW config with guarded read-only adapters.

    Injected adapters must already produce normalized OptionPreview objects.
    Bus search must return validated City::Point previews; its exact mappings
    are required. Raw AbhiBus MCP search text is never accepted.
    """
    if not isinstance(config, V2Config):
        raise ValueError('V2Config required')
    if type(enable_kiwi) is not bool:
        raise ValueError('enable_kiwi must be boolean')
    if any(x is not None and not callable(x) for x in (flight_search, bus_search, rail_search)):
        raise ValueError('Adapters must be callable')
    if bus_search is not None and not bus_point_mappings:
        raise ValueError('Curated bus point mappings required')
    if any(getattr(config, name) is not None for name in ('flight_search','bus_search','rail_search')):
        raise ValueError('Refusing to replace existing provider adapters')
    policy = GuardPolicy(max_calls_per_window=max_calls_per_window,
                         max_calls_per_session=max_calls_per_session)
    guard = ProviderGuard({name: policy for name in ('kiwi', 'bus', 'rail')}, enabled=True,
                          persistent_ledger=persistent_ledger,
                          search_id='v2-startup-fallback' if persistent_ledger is not None else None,
                          persistent_providers=persistent_providers,
                          inventory_cache=inventory_cache)
    bound = replace(config, guard=guard, flight_search=flight_search,
                    rail_search=rail_search, allow_live_flights=enable_kiwi,
                    max_queries=get_settings().routewise_live_max_queries, max_executions=get_settings().routewise_live_max_executions)
    if bus_search is not None:
        bound = with_validated_bus_search(bound, bus_search, bus_point_mappings)
    return bound
