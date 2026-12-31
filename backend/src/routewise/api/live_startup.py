"""Opt-in guarded provider initialization for existing V2. No calls at startup."""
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

def configure_live_v2(app):
    config = getattr(app.state, 'routewise_v2', None)
    if not isinstance(config, V2Config):
        return False
    rail_on = os.getenv('ROUTEWISE_LIVE_RAIL_ENABLED') == '1'
    community_path = os.getenv('ROUTEWISE_COMMUNITY_RAIL_DATASET')
    kiwi_on = os.getenv('ROUTEWISE_LIVE_FLIGHT_ENABLED') == '1' and os.getenv('ROUTEWISE_ENABLE_KIWI') == '1'
    bus_path = os.getenv('ROUTEWISE_REVIEWED_BUS_CONFIG')
    if not (rail_on or kiwi_on or bus_path):
        return False
    if any(getattr(config, k) is not None for k in ('rail_search','bus_search','flight_search')):
        raise ValueError('Existing V2 provider binding detected; refusing to replace it')
    rail_search = None
    if rail_on:
        if not os.getenv('ROUTEWISE_RAIL_API_KEY'):
            raise ValueError('Rail API credential missing')
        ledger_path = os.getenv('ROUTEWISE_PROVIDER_LEDGER_DB')
        if not ledger_path:
            raise ValueError('Persistent provider ledger required for live rail')
        if not Path(ledger_path).is_absolute() or not Path(ledger_path).is_file():
            raise ValueError('Live rail requires an existing absolute ledger path')
        from routewise.providers.live_budget_policy import make_live_rail_ledger
        ledger = make_live_rail_ledger(ledger_path)
        client = RailHttpClient(
            enabled=True,
            api_key=os.environ["ROUTEWISE_RAIL_API_KEY"],
            timeout_seconds=6
        )
        planner = RequestPlanner({'train': RailOperationProvider(client)}, ledger, ttl_seconds=30)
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
        bus_search = make_curated_bus_search(selections, max_quotes=2)
    flight_search = search_direct_flights if kiwi_on else None
    # Rail credits are already reserved by RequestPlanner, not by ProviderGuard.
    persist_modes = frozenset(name for name, active in (('bus', bus_search is not None),
                                                         ('kiwi', kiwi_on)) if active)
    persistent_ledger = None
    if persist_modes:
        path = os.getenv('ROUTEWISE_PROVIDER_LEDGER_DB')
        if not path or not Path(path).is_absolute() or not Path(path).is_file():
            raise ValueError('Existing absolute persistent ledger required for live bus/flight')
        persistent_ledger = PersistentCreditLedger(path,
            max_calls_per_search=12, max_credits_per_search=12,
            max_calls_daily=60, max_credits_daily=60,
            max_calls_monthly=600, max_credits_monthly=600)
    bound = with_live_provider_adapters(config,
        rail_search=rail_search, bus_search=bus_search,
        bus_point_mappings=mappings, flight_search=flight_search,
        enable_kiwi=kiwi_on, max_calls_per_window=3, max_calls_per_session=6,
        persistent_ledger=persistent_ledger, persistent_providers=persist_modes if persist_modes else None)
    app.state.routewise_v2 = bound
    return True
