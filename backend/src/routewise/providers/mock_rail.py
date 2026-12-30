from datetime import datetime, timezone
from .base import RailProvider, ProviderError
from .models import RailQuote
from .availability import normalize_status

class MockRailProvider(RailProvider):
    def __init__(self, records=None):
        self.records = records if records is not None else {}
        self.calls = 0

    def quote(self, query):
        self.calls += 1
        if query not in self.records:
            raise ProviderError('No mock fixture for query')
        row = self.records[query]
        fare = row.get('fare_inr')
        if fare is not None and (type(fare) is not int or fare < 0):
            raise ProviderError('Invalid mock fare')
        raw = str(row.get('status', 'UNKNOWN'))
        return RailQuote(query, fare, normalize_status(raw), raw, 'MOCK_RAIL', datetime.now(timezone.utc), 'MOCK')
