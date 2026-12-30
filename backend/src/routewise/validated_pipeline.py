"""Synthetic graph search plus mock provider quote validation; never live."""
from datetime import date
import os
from uuid import uuid4
from . import sqlite_pipeline
from .providers.models import RailQuery
from .providers.mock_rail import MockRailProvider
from .providers.unified_models import TransportQuery
from .providers.mock_multimodal import MockTransportProvider
from .providers.cost_control import CreditLedger
from .providers.request_planner import RequestPlanner
from .providers.planned_client import PlannedClient
from .providers.persistent_budget import PersistentCreditLedger
from .providers.multimodal_validator import validate_routes


def run_validated(day: date, origin='BLR', destination='DEL',
                  max_expansions=2000, max_results=10, max_intercity_legs=3,
                  max_duration_hours=72, allow_rac=False, path=None,
                  status_overrides=None, provider_budget=100,
                  candidate_multiplier=3, max_candidate_pool=50):
    """Validate returned candidates only, not every possible path.

    Train numbers beginning MOCK- are synthetic fixture identifiers, not real trains.
    status_overrides is intended for deterministic tests, not user/API input.
    """
    if not 1 <= max_results <= 50:
        raise ValueError('max_results must be between 1 and 50')
    if not 1 <= candidate_multiplier <= 10 or not 1 <= max_candidate_pool <= 50:
        raise ValueError('Invalid candidate-pool settings')
    candidate_limit = min(50, max_candidate_pool, max_results * candidate_multiplier)
    candidate_limit = max(max_results, candidate_limit)
    discovered = sqlite_pipeline.run(day, origin, destination, max_expansions,
                                     candidate_limit, max_intercity_legs,
                                     max_duration_hours, allow_rac, path=path)
    snapshot_day, graph = sqlite_pipeline.load_graph(path)
    if snapshot_day != day:
        raise ValueError('Snapshot date changed during search')
    mappings, records = {}, {'train': {}, 'bus': {}, 'flight': {}}
    for services_at_terminal in graph.services.values():
      for service in services_at_terminal:
        mode = service.mode
        if mode not in records:
            continue
        key = (mode, service.id)
        departure_day = service.depart.date().isoformat()
        if mode == 'train':
            query = RailQuery('MOCK-' + service.id, service.start,
                              service.end, departure_day, 'MOCK_CLASS')
        else:
            query = TransportQuery(mode, service.id, service.start,
                                   service.end, departure_day)
        mappings[key] = query
        status = (status_overrides or {}).get(key, service.status)
        records[mode][query] = {'fare_inr': service.fare, 'status': status}
    providers = {'train': MockRailProvider(records['train']),
                 'bus': MockTransportProvider('bus',records['bus']),
                 'flight': MockTransportProvider('flight',records['flight'])}
    ledger_path = os.getenv('ROUTEWISE_PROVIDER_LEDGER_DB')
    if ledger_path:
        ledger = PersistentCreditLedger(ledger_path,max_calls_per_search=3*provider_budget,
            max_credits_per_search=3*provider_budget,
            max_calls_daily=int(os.getenv('ROUTEWISE_PROVIDER_DAILY_CALLS','300')),
            max_credits_daily=int(os.getenv('ROUTEWISE_PROVIDER_DAILY_CREDITS','300')),
            max_calls_monthly=int(os.getenv('ROUTEWISE_PROVIDER_MONTHLY_CALLS','3000')),
            max_credits_monthly=int(os.getenv('ROUTEWISE_PROVIDER_MONTHLY_CREDITS','3000')))
    else:
        ledger = CreditLedger(max_calls_per_search=3*provider_budget,
            max_credits_per_search=3*provider_budget,
            max_calls_total=3*provider_budget,max_credits_total=3*provider_budget)
    planner=RequestPlanner(providers,ledger,ttl_seconds=60)
    search_id=uuid4().hex
    clients={mode:PlannedClient(mode,planner,search_id,max_calls=provider_budget) for mode in providers}
    validated = validate_routes(discovered['routes'], mappings, clients, allow_rac=allow_rac)
    def as_route(a):
        return {**a.route, 'total_fare_inr': a.total_fare_inr,
                'checked_by_mode': a.checked_by_mode,
                'estimated_local_transfer_inr': a.estimated_local_transfer_inr}
    return {
        'data_mode': 'SYNTHETIC', 'validation_mode': 'MOCK',
        'live_verified': False, 'optimality_guaranteed': False,
        'first_last_mile_included': False,
        'snapshot_date': discovered['snapshot_date'],
        'expanded_states': discovered['expanded_states'],
        'complete': discovered['complete'],
        'routes': [as_route(a) for a in validated['eligible'][:max_results]],
        'rejected_routes': [
            {'reasons': list(a.reasons), 'original_fare_inr': a.route.get('total_fare_inr')}
            for a in validated['rejected']],
        'candidate_count': len(discovered['routes']),
        'validated_count': len(validated['eligible']),
        'returned_count': min(max_results, len(validated['eligible'])),
        'candidate_pool_limit': candidate_limit,
        'provider_calls': {mode: client.calls for mode, client in clients.items()},
        'provider_incomplete': any(client.incomplete for client in clients.values()),
        'note': 'Mock quotes copied from synthetic snapshot; not real availability or fares.',
    }
