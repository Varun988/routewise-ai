from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum

class QuoteStatus(str, Enum):
    AVAILABLE = 'AVAILABLE'
    RAC = 'RAC'
    UNAVAILABLE = 'UNAVAILABLE'
    UNKNOWN = 'UNKNOWN'

@dataclass(frozen=True)
class TransportQuery:
    mode: str
    service_id: str
    origin_terminal: str
    destination_terminal: str
    journey_date: str
    fare_class: str = 'STANDARD'

    def __post_init__(self):
        date.fromisoformat(self.journey_date)
        if self.mode not in ('bus', 'flight'):
            raise ValueError('TransportQuery supports bus or flight; use RailQuery for trains')
        if not all((self.service_id, self.origin_terminal, self.destination_terminal, self.fare_class)):
            raise ValueError('Transport query fields must be nonempty')

@dataclass(frozen=True)
class TransportQuote:
    query: TransportQuery
    fare_inr: int | None
    status: QuoteStatus
    raw_status: str
    provider: str
    fetched_at: datetime
    source_mode: str = 'MOCK'

    def eligible(self, allow_rac=False):
        return self.status == QuoteStatus.AVAILABLE
