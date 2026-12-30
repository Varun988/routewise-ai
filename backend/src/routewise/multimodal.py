"""Validated, provider-agnostic multimodal itinerary contracts.

Amounts are integer INR; all datetimes must carry timezone offsets.
This module does not fetch inventory or claim booking guarantees.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Iterable


class JourneyError(ValueError):
    pass


class Mode(str, Enum):
    TRAIN = "TRAIN"
    BUS = "BUS"
    FLIGHT = "FLIGHT"


class Availability(str, Enum):
    CONFIRMED = "CONFIRMED"
    RAC = "RAC"
    WAITLIST = "WAITLIST"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Terminal:
    code: str
    name: str
    city: str

    def __post_init__(self):
        if any(not isinstance(v, str) or not v.strip() for v in (self.code, self.name, self.city)):
            raise JourneyError("Terminal code, name and city are required")


@dataclass(frozen=True)
class TravelLeg:
    mode: Mode
    service_id: str
    origin: Terminal
    destination: Terminal
    departure: datetime
    arrival: datetime
    fare_inr: int
    provider: str
    availability: Availability
    quoted_at: datetime
    quote_expires_at: datetime
    verified: bool = False

    def __post_init__(self):
        if not isinstance(self.mode, Mode) or not isinstance(self.availability, Availability):
            raise JourneyError("Invalid mode or availability")
        if not isinstance(self.origin, Terminal) or not isinstance(self.destination, Terminal):
            raise JourneyError("Invalid terminal")
        if self.origin.code == self.destination.code:
            raise JourneyError("Leg endpoints must differ")
        if not isinstance(self.service_id, str) or not self.service_id.strip():
            raise JourneyError("Service identifier required")
        if not isinstance(self.provider, str) or not self.provider.strip():
            raise JourneyError("Provider required")
        for value in (self.departure, self.arrival, self.quoted_at, self.quote_expires_at):
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise JourneyError("Timezone-aware timestamps required")
        if self.arrival <= self.departure:
            raise JourneyError("Arrival must follow departure")
        if type(self.fare_inr) is not int or self.fare_inr < 0:
            raise JourneyError("Fare must be nonnegative integer INR")
        if self.quote_expires_at <= self.quoted_at:
            raise JourneyError("Quote expiry must follow quote time")
        if type(self.verified) is not bool:
            raise JourneyError("Verified must be boolean")

    def eligible(self, *, at: datetime, allow_rac: bool = False) -> bool:
        if not isinstance(at, datetime) or at.tzinfo is None or at.utcoffset() is None:
            raise JourneyError("Timezone-aware evaluation time required")
        if type(allow_rac) is not bool:
            raise JourneyError("Invalid RAC policy")
        return (self.verified and self.quoted_at <= at < self.quote_expires_at
                and (self.availability == Availability.CONFIRMED
                     or (allow_rac and self.availability == Availability.RAC)))


@dataclass(frozen=True)
class Journey:
    legs: tuple[TravelLeg, ...]
    total_fare_inr: int
    duration_minutes: int
    transfers: int


def build_journey(legs: Iterable[TravelLeg], *, at: datetime, allow_rac: bool = False,
                  minimum_transfer_minutes: int = 45, maximum_duration_days: int = 7) -> Journey:
    legs = tuple(legs)
    if not legs or any(not isinstance(x, TravelLeg) for x in legs):
        raise JourneyError("At least one valid leg required")
    if type(minimum_transfer_minutes) is not int or minimum_transfer_minutes < 0:
        raise JourneyError("Invalid minimum transfer")
    if type(maximum_duration_days) is not int or maximum_duration_days < 1:
        raise JourneyError("Invalid maximum duration")
    if any(not leg.eligible(at=at, allow_rac=allow_rac) for leg in legs):
        raise JourneyError("Unverified, stale or ineligible leg")
    for previous, following in zip(legs, legs[1:]):
        # Require the exact terminal. Same-city transfers need an explicit transfer leg.
        if previous.destination.code != following.origin.code:
            raise JourneyError("Connection terminals differ")
        if following.departure < previous.arrival + timedelta(minutes=minimum_transfer_minutes):
            raise JourneyError("Insufficient transfer time")
    elapsed = legs[-1].arrival - legs[0].departure
    if elapsed <= timedelta(0) or elapsed > timedelta(days=maximum_duration_days):
        raise JourneyError("Invalid journey duration")
    return Journey(legs, sum(x.fare_inr for x in legs), int(elapsed.total_seconds() // 60), len(legs)-1)


def rank_journeys(journeys: Iterable[Journey], *, priority: str = "CHEAPEST") -> list[Journey]:
    if priority not in ("CHEAPEST", "FASTEST"):
        raise JourneyError("Priority must be CHEAPEST or FASTEST")
    result = list(journeys)
    if any(not isinstance(j, Journey) for j in result):
        raise JourneyError("Invalid journey")
    if priority == "CHEAPEST":
        return sorted(result, key=lambda j: (j.total_fare_inr, j.duration_minutes, j.transfers))
    return sorted(result, key=lambda j: (j.duration_minutes, j.total_fare_inr, j.transfers))
