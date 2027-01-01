"""One-shot structured AbhiBus quote preview; not booking or route eligibility."""
from dataclasses import asdict
from datetime import datetime, timezone
from .core.config import get_settings
from .providers.abhibus_mcp import quote_seats
from .providers.abhibus_quote import normalize_seat_quote

class BusLiveDisabled(RuntimeError):
    pass


def preview_bus_quote(*, bus_ref, seat, boarding_point, dropping_point, quote_func=None):
    injected = quote_func is not None
    if not injected and not get_settings().routewise_live_bus_enabled:
        raise BusLiveDisabled('Live bus quote disabled; set ROUTEWISE_LIVE_BUS_ENABLED=1 for a local one-shot read-only call')
    if not isinstance(seat, str) or not seat.strip():
        raise ValueError('Seat required')
    fetch = quote_func if injected else quote_seats
    response = fetch(bus_ref, [seat], boarding_point, dropping_point)
    normalized = normalize_seat_quote(response,
        expected_bus_ref=bus_ref, expected_seat=seat,
        expected_boarding=boarding_point, expected_dropping=dropping_point)
    # Captured when our client receives the quote; not a provider-signed freshness guarantee.
    observed_at = datetime.now(timezone.utc).isoformat()
    return {
        'data_mode':'PROVIDER_QUOTE', 'provider':'ABHIBUS_MCP',
        'live_verified':False, 'booking_guaranteed':False,
        'eligible_for_multimodal_ranking':False,
        'observed_at':observed_at,
        'bus_ref':normalized.bus_ref, 'operator':normalized.operator,
        'seat':normalized.seat, 'travel_date':normalized.travel_date.isoformat(),
        'boarding_point':normalized.boarding_point,
        'dropping_point':normalized.dropping_point,
        'boarding_at':normalized.boarding_at.isoformat(),
        'dropping_at':normalized.dropping_at.isoformat(),
        'fare_paise':normalized.fare_paise,
        'fare_inr':f'{normalized.fare_paise // 100}.{normalized.fare_paise % 100:02d}',
        'currency':'INR', 'taxes_included':normalized.taxes_included,
        'note':'Read-only seat quote. No seat held, booking performed, or multimodal eligibility established.'
    }
