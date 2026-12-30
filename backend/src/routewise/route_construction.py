"""Construct and rank scheduled-feasible *previews*, never confirmed itineraries.

Candidate inventory is supplied by callers. No provider calls, bookings, inferred
local transfers, or fabricated fares. Transfer estimates must be explicitly supplied.
"""
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterable
from .option_previews import OptionPreview
from .transfer_feasibility import LocalTransfer, TransferPolicy, evaluate_connection, evaluate_itinerary


class RouteConstructionError(ValueError):
    pass


def _stop(value):
    if not isinstance(value, str) or not value.strip():
        raise RouteConstructionError('Nonempty stop required')
    return value.strip().casefold()


@dataclass(frozen=True)
class CandidateRoute:
    legs: tuple[OptionPreview, ...]
    transfers: tuple[LocalTransfer | None, ...]
    total_fare_paise: int
    duration_minutes: int
    connections: tuple[dict, ...]
    schedule_feasible: bool
    verified_itinerary: bool = False
    booking_guaranteed: bool = False

    @property
    def modes(self):
        return tuple(leg.mode.value for leg in self.legs)

    @property
    def availability(self):
        return tuple(leg.availability_status for leg in self.legs)

    @property
    def provenance(self):
        return tuple({'provider':leg.provider, 'data_mode':leg.data_mode,
                      'observed_at':leg.observed_at.isoformat(),
                      'verified':leg.verified, 'availability':leg.availability_status}
                     for leg in self.legs)


def construct_routes(candidates: Iterable[OptionPreview], *, origin_stop: str,
                     destination_stop: str, local_transfers: Iterable[LocalTransfer] = (),
                     priority: str = 'CHEAPEST', max_legs: int = 3,
                     max_results: int = 10, max_candidates: int = 200,
                     policy: TransferPolicy | None = None) -> list[CandidateRoute]:
    """Bounded path enumeration using exact stop names or explicit local transfers.

    This is NOT globally optimal against unqueried inventory. No path can be marked
    live-verified or bookable by this preview-only engine.
    """
    if priority not in ('CHEAPEST','FASTEST'):
        raise RouteConstructionError('Priority must be CHEAPEST or FASTEST')
    if type(max_legs) is not int or not 1 <= max_legs <= 4:
        raise RouteConstructionError('max_legs must be 1..4')
    if type(max_results) is not int or not 1 <= max_results <= 50:
        raise RouteConstructionError('max_results must be 1..50')
    if type(max_candidates) is not int or not 1 <= max_candidates <= 1000:
        raise RouteConstructionError('max_candidates must be 1..1000')
    source, target = _stop(origin_stop), _stop(destination_stop)
    if source == target:
        raise RouteConstructionError('Origin and destination must differ')
    options = tuple(candidates)
    if len(options) > max_candidates or any(not isinstance(x, OptionPreview) for x in options):
        raise RouteConstructionError('Invalid or excessive candidate inventory')
    transfer_list = tuple(local_transfers)
    if len(transfer_list) > 100 or any(not isinstance(t, LocalTransfer) for t in transfer_list):
        raise RouteConstructionError('Invalid local transfer inventory')
    if policy is None:
        policy = TransferPolicy()
    if not isinstance(policy, TransferPolicy):
        raise RouteConstructionError('Invalid transfer policy')
    # Multiple estimates for the same stop pair are permitted and evaluated separately.
    by_pair = {}
    for transfer in transfer_list:
        by_pair.setdefault((_stop(transfer.origin_stop), _stop(transfer.destination_stop)), []).append(transfer)
    options = sorted(options, key=lambda x: (x.departure,x.arrival,x.fare_paise,x.service_id))
    found = []
    seen = set()
    expansions = 0
    max_expansions = 20000

    def emit(path, transfers):
        check = evaluate_itinerary(path, transfers=transfers, policy=policy)
        if not check['schedule_feasible']:
            return
        identity = (tuple((x.provider,x.service_id,x.origin_stop,x.destination_stop,
                           x.departure.isoformat(),x.arrival.isoformat(),x.fare_paise) for x in path),
                    tuple((t.origin_stop,t.destination_stop,t.duration_minutes,t.fare_paise) if t else None for t in transfers))
        if identity in seen:
            return
        seen.add(identity)
        found.append(CandidateRoute(tuple(path),tuple(transfers),check['total_fare_paise'],
                    check['duration_minutes'],tuple(check['connections']),True))

    def walk(path, transfers, visited):
        nonlocal expansions
        if expansions >= max_expansions:
            return
        current = _stop(path[-1].destination_stop) if path else source
        if current == target and path:
            emit(path,transfers)
            return
        if len(path) >= max_legs:
            return
        for leg in options:
            if expansions >= max_expansions:
                return
            start, end = _stop(leg.origin_stop), _stop(leg.destination_stop)
            if end in visited or start == end or leg in path:
                continue
            if not path:
                if start != source:
                    continue
                expansions += 1
                walk(path+(leg,),transfers,visited|{end})
                continue
            previous = path[-1]
            if leg.departure <= previous.arrival:
                continue
            possible = [None] if current == start else by_pair.get((current,start),())
            for transfer in possible:
                if expansions >= max_expansions:
                    return
                result = evaluate_connection(previous,leg,local_transfer=transfer,policy=policy)
                if not result['schedule_feasible']:
                    continue
                expansions += 1
                walk(path+(leg,),transfers+(transfer,),visited|{start,end})

    walk((),(),{source})
    if priority == 'CHEAPEST':
        found.sort(key=lambda r:(r.total_fare_paise,r.duration_minutes,len(r.legs)))
    else:
        found.sort(key=lambda r:(r.duration_minutes,r.total_fare_paise,len(r.legs)))
    return found[:max_results]
