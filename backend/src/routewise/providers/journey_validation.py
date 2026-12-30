"""Offline post-search railway validation; does not claim live-bookable journeys."""
from dataclasses import dataclass
from .base import ProviderError
from .budget import BudgetExceeded
from .models import RailQuery

@dataclass(frozen=True)
class JourneyAssessment:
    eligible: bool
    total_fare_inr: int | None
    rail_legs_checked: int
    nonrail_intercity_legs_unverified: int
    reasons: tuple[str, ...]
    route: dict


def assess_journey(route: dict, queries: dict[str, RailQuery], client, *, allow_rac=False):
    """Validate all rail legs. Nonrail legs retain synthetic fares, never live status.

    `queries` explicitly maps synthetic service IDs to rail queries. No guesses about
    train numbers, classes or quotas are permitted.
    """
    reasons = []
    checked = 0
    nonrail = 0
    total = 0
    for leg in route.get('legs', []):
        if leg.get('kind') == 'INTERCITY' and leg.get('mode') == 'train':
            service_id = leg.get('service_id')
            query = queries.get(service_id)
            if query is None:
                reasons.append(f'{service_id}: no explicit railway query mapping')
                continue
            try:
                result = client.quote(query)
            except (ProviderError, BudgetExceeded) as exc:
                reasons.append(f'{service_id}: {type(exc).__name__}')
                continue
            checked += 1
            quote = result.quote
            if not quote.eligible(allow_rac=allow_rac):
                reasons.append(f'{service_id}: {quote.availability.value}')
            if quote.fare_inr is None:
                reasons.append(f'{service_id}: fare missing')
            else:
                total += quote.fare_inr
        else:
            fare = leg.get('fare_inr')
            if type(fare) is not int or fare < 0:
                reasons.append('nonrail leg: invalid or missing fare')
            else:
                total += fare
            if leg.get('kind') == 'INTERCITY':
                nonrail += 1
    if not route.get('legs'):
        reasons.append('empty journey')
    return JourneyAssessment(not reasons, total if not reasons else None, checked, nonrail, tuple(reasons), route)


def assess_routes(routes, queries, client, *, allow_rac=False):
    """Return eligible assessments ranked by mixed mock-quote/synthetic total.

    Not a global optimum, not live availability, and not a booking guarantee.
    """
    assessments = [assess_journey(r, queries, client, allow_rac=allow_rac) for r in routes]
    eligible = sorted((a for a in assessments if a.eligible), key=lambda a: (a.total_fare_inr, a.route.get('duration_minutes', 0)))
    rejected = [a for a in assessments if not a.eligible]
    return {'eligible': eligible, 'rejected': rejected, 'source_mode': 'MOCK_AND_SYNTHETIC', 'live_verified': False}
