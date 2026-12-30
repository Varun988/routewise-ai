"""Offline complete-journey validation for train, bus and flight legs."""
from dataclasses import dataclass
from .base import ProviderError
from .budget import BudgetExceeded

@dataclass(frozen=True)
class MultimodalAssessment:
    eligible: bool
    total_fare_inr: int | None
    checked_by_mode: dict
    reasons: tuple[str, ...]
    estimated_local_transfer_inr: int
    route: dict


def validate_journey(route, mappings, clients, *, allow_rac=False):
    """mappings: (mode, service_id) -> RailQuery or TransportQuery.

    Each mode must have a client exposing quote(query) -> QuoteResult.
    Unknown/unmapped/failed legs fail closed. Local transfers remain estimates.
    """
    reasons, checked = [], {'train': 0, 'bus': 0, 'flight': 0}
    total, local_cost = 0, 0
    legs = route.get('legs', [])
    if not legs:
        reasons.append('empty journey')
    for index, leg in enumerate(legs):
        kind, mode = leg.get('kind'), leg.get('mode')
        if kind == 'LOCAL_TRANSFER':
            fare = leg.get('fare_inr')
            if type(fare) is not int or fare < 0:
                reasons.append(f'leg {index}: missing local transfer estimate')
            else:
                total += fare
                local_cost += fare
            continue
        if kind != 'INTERCITY' or mode not in checked:
            reasons.append(f'leg {index}: unsupported leg type')
            continue
        service_id = leg.get('service_id')
        query = mappings.get((mode, service_id))
        client = clients.get(mode)
        if query is None or client is None:
            reasons.append(f'{mode}/{service_id}: missing mapping or provider')
            continue
        if mode in ('bus', 'flight') and (query.mode != mode or query.service_id != service_id):
            reasons.append(f'{mode}/{service_id}: mismatched query')
            continue
        if mode == 'train' and (not getattr(query, 'train_number', None)):
            reasons.append(f'{mode}/{service_id}: invalid rail query')
            continue
        try:
            result = client.quote(query)
        except (ProviderError, BudgetExceeded) as exc:
            reasons.append(f'{mode}/{service_id}: {type(exc).__name__}')
            continue
        quote = result.quote
        checked[mode] += 1
        if not quote.eligible(allow_rac=allow_rac):
            status = getattr(quote, 'availability', getattr(quote, 'status', None))
            reasons.append(f'{mode}/{service_id}: {getattr(status, "value", "UNKNOWN")}')
        if quote.fare_inr is None:
            reasons.append(f'{mode}/{service_id}: fare missing')
        else:
            total += quote.fare_inr
    return MultimodalAssessment(not reasons, total if not reasons else None,
                                checked, tuple(reasons), local_cost, route)


def validate_routes(routes, mappings, clients, *, allow_rac=False):
    assessments = [validate_journey(route, mappings, clients, allow_rac=allow_rac) for route in routes]
    eligible = sorted((a for a in assessments if a.eligible),
                      key=lambda a: (a.total_fare_inr, a.route.get('duration_minutes', 0)))
    return {'eligible': eligible, 'rejected': [a for a in assessments if not a.eligible],
            'source_mode': 'MOCK_WITH_ESTIMATED_LOCAL_TRANSFERS', 'live_verified': False,
            'optimality_guaranteed': False}
