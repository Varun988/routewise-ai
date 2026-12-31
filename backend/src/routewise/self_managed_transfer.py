"""Conditional, unpriced self-managed transfers for RouteWise V2.

This does not turn a missing local transfer into a verified feasible connection.
Existing evaluate_connection/evaluate_itinerary remain authoritative.
"""
from dataclasses import dataclass
from .transfer_feasibility import evaluate_connection, evaluate_itinerary, TransferPolicy


@dataclass(frozen=True)
class SelfManagedAssessment:
    status: str
    schedule_feasible: bool
    verified_itinerary: bool
    booking_guaranteed: bool
    transfer_time_verified: bool
    transfer_fare_included: bool
    reasons: tuple
    connection_gap_minutes: float
    minimum_known_buffer_minutes: int
    note: str


def classify_connection(check):
    """Classify existing deterministic connection result, never remove safety reasons."""
    if not isinstance(check,dict):
        raise ValueError('Connection check required')
    reasons=check.get('reasons')
    gap=check.get('connection_gap_minutes')
    required=check.get('required_connection_minutes')
    if not isinstance(reasons,list) or not isinstance(gap,(int,float)) or isinstance(gap,bool) or not isinstance(required,int):
        raise ValueError('Invalid connection check')
    if not all(isinstance(r,str) for r in reasons):
        raise ValueError('Invalid reasons')
    missing='EXPLICIT_LOCAL_TRANSFER_REQUIRED' in reasons
    hard=tuple(r for r in reasons if r!='EXPLICIT_LOCAL_TRANSFER_REQUIRED')
    if hard:
        status='REJECTED'
    elif missing:
        status='CONDITIONAL_SELF_MANAGED'
    else:
        status='SCHEDULE_FEASIBLE_UNVERIFIED'
    return SelfManagedAssessment(
        status=status,
        schedule_feasible=(status=='SCHEDULE_FEASIBLE_UNVERIFIED'),
        verified_itinerary=False,
        booking_guaranteed=False,
        transfer_time_verified=not missing,
        transfer_fare_included=not missing,
        reasons=tuple(reasons),
        connection_gap_minutes=float(gap),
        minimum_known_buffer_minutes=required,
        note=('Local transport is self-managed. Transfer time and cost are excluded; '
              'do not present as a confirmed feasible or fully priced itinerary.' if missing
              else 'Scheduled connection check only; no booking or availability guarantee.')
    )


def assess_connection(previous, following, *, policy=None):
    """Reuse existing engine, deliberately omitting unknown local transfer."""
    check=evaluate_connection(previous,following,local_transfer=None,policy=policy)
    return classify_connection(check)


def assess_itinerary(legs, *, policy=None):
    """Conditional multi-leg display, not a replacement for route ranking.

    Known leg fares only. Unknown local transfers are never counted as zero fare.
    """
    legs=tuple(legs)
    checks=[assess_connection(a,b,policy=policy) for a,b in zip(legs,legs[1:])]
    existing=evaluate_itinerary(legs,transfers=[None]*(len(legs)-1),policy=policy)
    rejected=any(c.status=='REJECTED' for c in checks)
    missing=any('EXPLICIT_LOCAL_TRANSFER_REQUIRED' in c.reasons for c in checks)
    rejected=rejected or (not existing['schedule_feasible'] and not missing)
    return {
        'status':'REJECTED' if rejected else ('CONDITIONAL_SELF_MANAGED' if missing else 'SCHEDULE_FEASIBLE_UNVERIFIED'),
        'schedule_feasible':bool(existing['schedule_feasible']) and not missing,
        'verified_itinerary':False,
        'booking_guaranteed':False,
        'known_leg_fare_paise':sum(x.fare_paise for x in legs),
        'total_fare_is_complete':not missing,
        'unpriced_local_transfers':sum('EXPLICIT_LOCAL_TRANSFER_REQUIRED' in c.reasons for c in checks),
        'duration_minutes':existing['duration_minutes'],
        'connections':[{'status':c.status,'reasons':list(c.reasons),
                        'connection_gap_minutes':c.connection_gap_minutes,
                        'minimum_known_buffer_minutes':c.minimum_known_buffer_minutes,
                        'transfer_time_verified':c.transfer_time_verified,
                        'transfer_fare_included':c.transfer_fare_included} for c in checks],
        'note':'Self-managed terminal changes are conditional; local time and fare are unknown. Do not rank as verified feasible.'
    }
