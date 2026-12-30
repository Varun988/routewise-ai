from datetime import datetime, timezone
from .base import ProviderError
from .unified_models import QuoteStatus, TransportQuote

# Status mapping is illustrative; live providers require provider-specific parsers.
STATUSES = {
    'AVAILABLE': QuoteStatus.AVAILABLE, 'SEATS_AVAILABLE': QuoteStatus.AVAILABLE,
    'SOLD_OUT': QuoteStatus.UNAVAILABLE, 'FULL': QuoteStatus.UNAVAILABLE,
    'CANCELLED': QuoteStatus.UNAVAILABLE, 'UNAVAILABLE': QuoteStatus.UNAVAILABLE,
}

class MockTransportProvider:
    def __init__(self, mode, records=None):
        if mode not in ('bus', 'flight'):
            raise ValueError('Expected bus or flight')
        self.mode = mode
        self.records = records if records is not None else {}
        self.calls = 0

    def quote(self, query):
        self.calls += 1
        if query.mode != self.mode or query not in self.records:
            raise ProviderError('Missing or mismatched mock inventory')
        row = self.records[query]
        fare = row.get('fare_inr')
        if fare is not None and (type(fare) is not int or fare < 0):
            raise ProviderError('Invalid mock fare')
        raw = str(row.get('status', 'UNKNOWN')).strip().upper()
        return TransportQuote(query, fare, STATUSES.get(raw, QuoteStatus.UNKNOWN), raw,
                              'MOCK_' + self.mode.upper(), datetime.now(timezone.utc))
