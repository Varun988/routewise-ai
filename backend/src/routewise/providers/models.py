from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

class Availability(str, Enum):
    CONFIRMED = 'CONFIRMED'
    RAC = 'RAC'
    WAITLIST = 'WAITLIST'
    UNKNOWN = 'UNKNOWN'

@dataclass(frozen=True)
class RailQuery:
    train_number: str
    origin_station: str
    destination_station: str
    journey_date: str
    travel_class: str
    quota: str = 'GN'

    def __post_init__(self):
        date.fromisoformat(self.journey_date)
        if not all((self.train_number, self.origin_station, self.destination_station, self.travel_class, self.quota)):
            raise ValueError('All rail query fields are required')

@dataclass(frozen=True)
class RailQuote:
    query: RailQuery
    fare_inr: int | None
    availability: Availability
    raw_status: str
    provider: str
    fetched_at: datetime
    source_mode: str

    def eligible(self, allow_rac=False):
        return self.availability == Availability.CONFIRMED or (allow_rac and self.availability == Availability.RAC)
