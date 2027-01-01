"""Bind the existing rail comparison to the guarded multimodal adapter.

This does not create a planner or a live client. Graph TRAIN query endpoints
must be explicit station codes, not city names. No implicit station mapping.
The caller owns planner credit controls and supplies a per-search ID factory.
"""
from datetime import date, datetime
from .provider_adapters import make_rail_search, effective_rail_rac
from .providers.rail_compare import compare_rail
from .providers.rail_http import station, token


class RailAdapterConfigurationError(ValueError):
    pass


def make_planned_rail_search(planner, search_id_factory, *,
                             allowed_stations, travel_class='3A', quota='GN',
                             max_candidates=3, allow_rac=False,
                             require_cancellation=False,
                             cancellation_snapshot=None,
                             cancellation_now=None,
                             allow_indicative_fares=False,
                             community_dataset_path=None):
    if not callable(search_id_factory) or planner is None or not callable(getattr(planner, 'execute', None)):
        raise RailAdapterConfigurationError('Configured planner and search ID factory required')
    if not isinstance(allowed_stations, (set, frozenset, tuple)) or not allowed_stations:
        raise RailAdapterConfigurationError('Explicit station allowlist required')
    stations = frozenset(station(x) for x in allowed_stations)
    if community_dataset_path is not None and not isinstance(community_dataset_path,(str,__import__('os').PathLike)):
        raise RailAdapterConfigurationError('Invalid community dataset path')
    token(travel_class)
    token(quota)
    if type(max_candidates) is not int or not 1 <= max_candidates <= 10:
        raise RailAdapterConfigurationError('max_candidates must be 1..10')
    if (type(allow_rac) is not bool or type(require_cancellation) is not bool
            or type(allow_indicative_fares) is not bool):
        raise RailAdapterConfigurationError('Boolean policies required')

    def compare(*, origin, destination, journey_date):
        if not isinstance(journey_date, date) or isinstance(journey_date, datetime):
            raise RailAdapterConfigurationError('Date required')
        # Fail closed on city names: the caller must provide station-code edges.
        source, target = station(origin.upper()), station(destination.upper())
        if source not in stations or target not in stations:
            raise RailAdapterConfigurationError('Station not in configured allowlist')
        if source == target:
            raise RailAdapterConfigurationError('Identical stations')
        search_id = search_id_factory()
        if not isinstance(search_id, str) or not search_id.strip():
            raise RailAdapterConfigurationError('Nonempty search ID required')
        explicit_candidates=None
        if community_dataset_path is not None:
            from .community_rail_discovery import discover_from_file
            discovery=discover_from_file(community_dataset_path,origin=source,
                destination=target,journey_date=journey_date,max_candidates=max_candidates)
            explicit_candidates=tuple(c.train_number for c in discovery.candidates)
        comparison = compare_rail(planner, search_id, origin=source, destination=target,
                            travel_date=journey_date, travel_class=travel_class,
                            quota=quota, max_candidates=max_candidates,
                            allow_rac=effective_rail_rac(allow_rac),
                            require_cancellation=require_cancellation,
                            cancellation_snapshot=cancellation_snapshot,
                            cancellation_now=cancellation_now,
                            fetch_cancellation=False,
                            allow_indicative_fares=allow_indicative_fares,
                            **({'candidate_numbers':explicit_candidates,'diagnostic_categories':True} if community_dataset_path is not None else {}))
        from .rail_lookup_trace import record_comparison
        record_comparison(comparison)
        return comparison

    # The v0.11.1 bridge rejects stale quotes and incomplete comparisons.
    return make_rail_search(compare, allow_rac=allow_rac,
                            allow_indicative_fares=allow_indicative_fares)
