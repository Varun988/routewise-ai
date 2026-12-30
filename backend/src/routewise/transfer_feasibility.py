"""Conservative scheduled connection feasibility for unverified option previews.

Buffers are configurable *planning assumptions*, not provider guarantees.
No inferred same-city travel, provider calls, or booking guarantees.
"""
from dataclasses import dataclass
from datetime import timedelta
from .multimodal import Mode
from .option_previews import OptionPreview


class TransferError(ValueError):
    pass


# Minutes. Airline requirements and station layout vary; tune with evidence.
EXIT_MINUTES = {Mode.TRAIN: 15, Mode.BUS: 10, Mode.FLIGHT: 30}
BOARDING_MINUTES = {Mode.TRAIN: 30, Mode.BUS: 20, Mode.FLIGHT: 120}


@dataclass(frozen=True)
class LocalTransfer:
    """Explicit stop-to-stop transfer estimate (not verified traffic information)."""
    origin_stop: str
    destination_stop: str
    duration_minutes: int
    fare_paise: int

    def __post_init__(self):
        if any(not isinstance(v, str) or not v.strip() for v in
               (self.origin_stop, self.destination_stop)):
            raise TransferError('Transfer endpoints required')
        if self.origin_stop.strip().casefold() == self.destination_stop.strip().casefold():
            raise TransferError('Local transfer endpoints must differ')
        if type(self.duration_minutes) is not int or self.duration_minutes <= 0:
            raise TransferError('Transfer duration must be positive integer minutes')
        if type(self.fare_paise) is not int or self.fare_paise < 0:
            raise TransferError('Transfer fare must be nonnegative integer paise')


@dataclass(frozen=True)
class TransferPolicy:
    safety_margin_minutes: int = 30
    maximum_wait_minutes: int = 720
    max_total_duration_days: int = 7

    def __post_init__(self):
        if type(self.safety_margin_minutes) is not int or not 0 <= self.safety_margin_minutes <= 1440:
            raise TransferError('Invalid safety margin')
        if type(self.maximum_wait_minutes) is not int or not 1 <= self.maximum_wait_minutes <= 10080:
            raise TransferError('Invalid maximum wait')
        if type(self.max_total_duration_days) is not int or not 1 <= self.max_total_duration_days <= 30:
            raise TransferError('Invalid journey duration limit')


def evaluate_connection(previous: OptionPreview, following: OptionPreview, *,
                        local_transfer: LocalTransfer | None = None,
                        policy: TransferPolicy | None = None) -> dict:
    """Evaluate one scheduled connection; never assert confirmed feasibility."""
    if not isinstance(previous, OptionPreview) or not isinstance(following, OptionPreview):
        raise TransferError('Expected option previews')
    if local_transfer is not None and not isinstance(local_transfer, LocalTransfer):
        raise TransferError('Invalid local transfer')
    if policy is None:
        policy = TransferPolicy()
    if not isinstance(policy, TransferPolicy):
        raise TransferError('Invalid transfer policy')
    source = previous.destination_stop.strip().casefold()
    target = following.origin_stop.strip().casefold()
    same_stop = source == target
    reasons = []
    if same_stop and local_transfer is not None:
        raise TransferError('Do not add local transfer for same stop')
    if not same_stop and local_transfer is None:
        reasons.append('EXPLICIT_LOCAL_TRANSFER_REQUIRED')
    if local_transfer is not None and (
        local_transfer.origin_stop.strip().casefold() != source or
        local_transfer.destination_stop.strip().casefold() != target
    ):
        raise TransferError('Local transfer endpoints do not match journey stops')
    travel_minutes = local_transfer.duration_minutes if local_transfer else 0
    transfer_fare_paise = local_transfer.fare_paise if local_transfer else 0
    exit_minutes = EXIT_MINUTES[previous.mode]
    boarding_minutes = BOARDING_MINUTES[following.mode]
    required_minutes = exit_minutes + travel_minutes + boarding_minutes + policy.safety_margin_minutes
    gap_minutes = (following.departure - previous.arrival).total_seconds() / 60
    if gap_minutes < 0:
        reasons.append('NEXT_DEPARTURE_BEFORE_ARRIVAL')
    elif gap_minutes < required_minutes:
        reasons.append('INSUFFICIENT_CONNECTION_TIME')
    if gap_minutes > policy.maximum_wait_minutes:
        reasons.append('WAIT_EXCEEDS_POLICY')
    if following.arrival - previous.departure > timedelta(days=policy.max_total_duration_days):
        reasons.append('JOURNEY_EXCEEDS_POLICY')
    return {
        'schedule_feasible': not reasons,
        'verified_itinerary': False,
        'reasons': reasons,
        'arrival_stop': previous.destination_stop,
        'next_departure_stop': following.origin_stop,
        'arrival_at': previous.arrival.isoformat(),
        'next_departure_at': following.departure.isoformat(),
        'connection_gap_minutes': round(gap_minutes, 2),
        'required_connection_minutes': required_minutes,
        'local_transfer_minutes': travel_minutes,
        'local_transfer_fare_paise': transfer_fare_paise,
        'earliest_next_departure_at': (previous.arrival + timedelta(minutes=required_minutes)).isoformat(),
        'note': 'Scheduled feasibility only. Provider availability, delays, terminal identity and traffic are not verified.'
    }


def evaluate_itinerary(legs, *, transfers=None, policy=None) -> dict:
    """Preview full itinerary including explicit transfer fares, without claiming bookability."""
    legs = tuple(legs)
    if not legs or any(not isinstance(x, OptionPreview) for x in legs):
        raise TransferError('At least one valid preview leg required')
    if transfers is None:
        transfers = (None,) * (len(legs) - 1)
    else:
        transfers = tuple(transfers)
    if len(transfers) != len(legs) - 1:
        raise TransferError('Exactly one transfer specification per connection required')
    if policy is None:
        policy = TransferPolicy()
    if not isinstance(policy, TransferPolicy):
        raise TransferError('Invalid transfer policy')
    checks = [evaluate_connection(a, b, local_transfer=t, policy=policy)
              for a, b, t in zip(legs, legs[1:], transfers)]
    elapsed = legs[-1].arrival - legs[0].departure
    reasons = []
    if elapsed <= timedelta(0) or elapsed > timedelta(days=policy.max_total_duration_days):
        reasons.append('JOURNEY_DURATION_INVALID')
    if any(not c['schedule_feasible'] for c in checks):
        reasons.append('CONNECTION_INFEASIBLE')
    fare_paise = sum(x.fare_paise for x in legs) + sum(c['local_transfer_fare_paise'] for c in checks)
    return {
        'schedule_feasible': not reasons,
        'verified_itinerary': False,
        'booking_guaranteed': False,
        'reasons': reasons,
        'connections': checks,
        'total_fare_paise': fare_paise,
        'duration_minutes': int(elapsed.total_seconds() // 60),
        'note': 'Illustrative comparison of quoted/unverified options, not an available bookable itinerary.'
    }
