from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True)
class Service:
    id: str
    mode: str
    origin: str
    destination: str
    depart: datetime
    arrive: datetime
    estimated_fare: int
    quoted_fare: int
    availability: str

@dataclass(frozen=True)
class Itinerary:
    legs: tuple[Service, ...]
    total_fare: int
    duration_minutes: int
    estimate_fare: int
