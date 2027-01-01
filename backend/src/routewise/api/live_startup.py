"""Opt-in guarded provider initialization for existing V2. No calls at startup."""
from routewise.core.config import get_settings
import json
import os
from pathlib import Path
from uuid import uuid4
from routewise.api.v2 import V2Config
from routewise.live_v2_binding import with_live_provider_adapters
from routewise.live_quote_adapters import make_curated_bus_search
from routewise.providers.rail_http import RailHttpClient, RailOperationProvider
from routewise.providers.request_planner import RequestPlanner
from routewise.providers.persistent_budget import PersistentCreditLedger
from routewise.planned_rail_adapter import make_planned_rail_search
from routewise.providers.kiwi_mcp import search_direct_flights


def _read_bus_config(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) != {'selections', 'point_mappings'}:
        raise ValueError('Expected reviewed bus selections and point_mappings')
    selections = {}
    for row in data['selections']:
        if not isinstance(row, dict) or set(row) != {'origin', 'destination', 'date', 'bus_ref', 'seat', 'boarding', 'dropping'}:
            raise ValueError('Invalid bus selection')
        key = (row['origin'].strip().casefold(), row['destination'].strip().casefold(), row['date'])
        selections.setdefault(key, []).append((row['bus_ref'], row['seat'], row['boarding'], row['dropping']))
    mappings = {}
    for row in data['point_mappings']:
        if not isinstance(row, dict) or set(row) != {'city', 'point', 'stop_id'}:
            raise ValueError('Invalid bus mapping')
        key = (row['city'], row['point'])
        if key in mappings: raise ValueError('Duplicate bus mapping')
        mappings[key] = row['stop_id']
    if not selections or not mappings:
        raise ValueError('Reviewed bus selections and mappings must be nonempty')
    return selections, mappings



def _review_community_rail_dataset(value):
    """Validate opt-in local research dataset; never read it at startup."""
    if not value:
        return None
    path=Path(value)
    if not path.is_absolute() or not path.is_file() or path.suffix.lower()!='.json':
        raise ValueError('Community railway dataset must be an existing absolute JSON file')
    if path.stat().st_size>100*1024*1024:
        raise ValueError('Community railway dataset exceeds 100 MiB')
    return str(path)

def _cache_namespace(settings):
    """Fingerprint reviewed adapter inputs and relevant code; never credentials."""
    import hashlib
    import json
    source = Path(__file__).resolve().parents[1]
    parts = {'schema': 2,
             'kiwi_enabled': bool(settings.routewise_enable_kiwi),
             'multi_terminal': bool(settings.routewise_multi_terminal_enabled)}
    for label, value in (('bus_review', settings.routewise_reviewed_bus_config),
                         ('v2_network', settings.routewise_v2_config_path)):
        if value:
            path = Path(value)
            if not path.is_file() or path.stat().st_size > 2_000_000:
                raise ValueError('Cache fingerprint source missing or oversized: ' + label)
            parts[label] = hashlib.sha256(path.read_bytes()).hexdigest()
    for module in ('bus_v2_binding.py', 'live_quote_adapters.py',
                   'providers/guarded_kiwi.py', 'providers/kiwi_mcp.py'):
        path = source / module
        if not path.is_file():
            raise ValueError('Cache fingerprint module missing')
        parts[module] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _make_inventory_cache(settings):
    """Create opt-in normalized inventory store, never a provider client."""
    value = settings.routewise_inventory_cache_db
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() not in ('.sqlite', '.sqlite3', '.db'):
        raise ValueError('Inventory cache requires an absolute SQLite database path')
    from routewise.inventory_cache_store import SQLiteInventoryCache
    return SQLiteInventoryCache(path, ttl_seconds=settings.routewise_inventory_cache_ttl_seconds,
                                namespace=_cache_namespace(settings))


def configure_live_v2(app):
    config = getattr(app.state, 'routewise_v2', None)
    if not isinstance(config, V2Config):
        return False
    settings = get_settings()
    rail_on = settings.routewise_live_rail_enabled
    community_path = settings.routewise_community_rail_dataset
    kiwi_on = settings.routewise_live_flight_enabled and settings.routewise_enable_kiwi
    bus_path = settings.routewise_reviewed_bus_config
    if not (rail_on or kiwi_on or bus_path):
        return False
    if any(getattr(config, k) is not None for k in ('rail_search','bus_search','flight_search')):
        raise ValueError('Existing V2 provider binding detected; refusing to replace it')
    rail_search = None
    if rail_on:
        if not settings.routewise_rail_api_key:
            raise ValueError('Rail API credential missing')
        ledger_path = settings.routewise_provider_ledger_db
        if not ledger_path:
            raise ValueError('Persistent provider ledger required for live rail')
        if not Path(ledger_path).is_absolute() or not Path(ledger_path).is_file():
            raise ValueError('Live rail requires an existing absolute ledger path')
        from routewise.providers.live_budget_policy import make_live_rail_ledger
        ledger = make_live_rail_ledger(ledger_path)
        client = RailHttpClient(
            enabled=True,
            api_key=settings.routewise_rail_api_key.get_secret_value(),
            timeout_seconds=settings.routewise_rail_timeout_seconds
        )
        planner = RequestPlanner({'train': RailOperationProvider(client)}, ledger, ttl_seconds=settings.routewise_rail_cache_ttl_seconds)
        stations = {stop.provider_code for stop in config.registry.stops if stop.mode.upper() == 'TRAIN'}
        if len(stations) < 2:
            raise ValueError('At least two reviewed railway stations required')
        reviewed_community_path = _review_community_rail_dataset(community_path)
        rail_search = make_planned_rail_search(planner, lambda: 'v2-live-rail-' + uuid4().hex,
            allowed_stations=stations, travel_class='3A', quota='GN',
            max_candidates=1, allow_rac=False,
            **({'community_dataset_path': reviewed_community_path} if reviewed_community_path else {}))
    bus_search = None
    mappings = None
    if bus_path:
        selections, mappings = _read_bus_config(bus_path)
        bus_search = make_curated_bus_search(selections, max_quotes=settings.routewise_bus_max_quotes)
    flight_search = search_direct_flights if kiwi_on else None
    # Rail credits are already reserved by RequestPlanner, not by ProviderGuard.
    persist_modes = frozenset(name for name, active in (('bus', bus_search is not None),
                                                         ('kiwi', kiwi_on)) if active)
    persistent_ledger = None
    if persist_modes:
        path = settings.routewise_provider_ledger_db
        if not path or not Path(path).is_absolute() or not Path(path).is_file():
            raise ValueError('Existing absolute persistent ledger required for live bus/flight')
        persistent_ledger = PersistentCreditLedger(path,
            max_calls_per_search=settings.routewise_ledger_calls_per_search, max_credits_per_search=settings.routewise_ledger_credits_per_search,
            max_calls_daily=settings.routewise_ledger_calls_daily, max_credits_daily=settings.routewise_ledger_credits_daily,
            max_calls_monthly=settings.routewise_ledger_calls_monthly, max_credits_monthly=settings.routewise_ledger_credits_monthly)
    inventory_cache = _make_inventory_cache(settings)
    bound = with_live_provider_adapters(config,
        rail_search=rail_search, bus_search=bus_search,
        bus_point_mappings=mappings, flight_search=flight_search,
        enable_kiwi=kiwi_on, max_calls_per_window=settings.routewise_guard_calls_per_window, max_calls_per_session=settings.routewise_guard_calls_per_session,
        persistent_ledger=persistent_ledger, persistent_providers=persist_modes if persist_modes else None,
        inventory_cache=inventory_cache)
    if settings.routewise_dynamic_bus_enabled:
        if not bus_path or not mappings or not bound.guard.persistent_ledger:
            raise ValueError('Dynamic bus requires reviewed mappings and persistent ledger')
        from dataclasses import replace as _replace
        from routewise.dynamic_bus_discovery import make_dynamic_bus_search
        from routewise.bus_v2_binding import with_validated_bus_search
        from routewise.bus_identity_bridge import BusPointResolver  # ROUTEWISE_4F_PHASE_B_STARTUP
        # ROUTEWISE_4F_PHASE_C_STARTUP: optional review-only SQLite observations.
        terminal_observer = None
        if settings.routewise_terminal_observations_db:
            observation_path = Path(settings.routewise_terminal_observations_db)
            if not observation_path.is_absolute() or observation_path.suffix.lower() not in ('.sqlite', '.sqlite3', '.db'):
                raise ValueError('Terminal observations require an absolute SQLite path')
            from routewise.inventory_cache_store import SQLiteBusTerminalObservations
            terminal_observer = SQLiteBusTerminalObservations(observation_path).observe
        dynamic = make_dynamic_bus_search(guard=bound.guard, point_mappings=mappings,
                                          max_operations=3,
                                          terminal_resolver=BusPointResolver(bound.registry, mappings),
                                          terminal_observer=terminal_observer)
        bound = with_validated_bus_search(_replace(bound, bus_search=None), dynamic, mappings)
    # Only curated BUS uses a fixed reviewed route/date coverage snapshot.
    # Dynamic discovery must not inherit this restrictive snapshot.
    if bus_search is not None and not settings.routewise_dynamic_bus_enabled:
        from dataclasses import replace as _replace
        bound = _replace(bound, curated_bus_coverage=frozenset(selections))
    app.state.routewise_v2 = bound
    return True
