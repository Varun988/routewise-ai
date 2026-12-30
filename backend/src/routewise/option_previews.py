"""Non-bookable price comparison previews; NOT verified journey ranking.

All prices are paise, all timestamps timezone-aware, and all connections are
explicit. A quote preview is never converted to a verified TravelLeg.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable
from .multimodal import Mode


class PreviewError(ValueError):
    pass


def _aware(value):
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None


@dataclass(frozen=True)
class OptionPreview:
    mode: Mode
    provider: str
    service_id: str
    origin_stop: str
    destination_stop: str
    departure: datetime
    arrival: datetime
    fare_paise: int
    observed_at: datetime
    availability_status: str = 'UNKNOWN'
    data_mode: str = 'PROVIDER_QUOTE'
    verified: bool = False
    booking_guaranteed: bool = False

    def __post_init__(self):
        if not isinstance(self.mode, Mode):
            raise PreviewError('Invalid transport mode')
        if any(not isinstance(v, str) or not v.strip() for v in
               (self.provider, self.service_id, self.origin_stop, self.destination_stop,
                self.availability_status, self.data_mode)):
            raise PreviewError('Missing preview field')
        if any(not _aware(v) for v in (self.departure, self.arrival, self.observed_at)):
            raise PreviewError('Timezone-aware timestamps required')
        if self.arrival <= self.departure:
            raise PreviewError('Arrival must follow departure')
        if type(self.fare_paise) is not int or self.fare_paise < 0:
            raise PreviewError('Fare must be nonnegative integer paise')
        if type(self.verified) is not bool or type(self.booking_guaranteed) is not bool:
            raise PreviewError('Invalid verification flags')
        if self.verified or self.booking_guaranteed:
            raise PreviewError('Preview cannot assert verification or booking guarantee')


def from_abhibus_quote(quote: dict) -> OptionPreview:
    if not isinstance(quote, dict) or quote.get('provider') != 'ABHIBUS_MCP':
        raise PreviewError('Expected AbhiBus structured quote')
    if quote.get('data_mode') != 'PROVIDER_QUOTE' or quote.get('currency') != 'INR':
        raise PreviewError('Invalid quote provenance or currency')
    if quote.get('live_verified') is not False or quote.get('booking_guaranteed') is not False:
        raise PreviewError('Quote verification flags invalid')
    if quote.get('eligible_for_multimodal_ranking') is not False:
        raise PreviewError('Quote must remain ineligible for verified ranking')
    try:
        return OptionPreview(
            mode=Mode.BUS, provider='ABHIBUS_MCP', service_id=quote['bus_ref'],
            origin_stop=quote['boarding_point'], destination_stop=quote['dropping_point'],
            departure=datetime.fromisoformat(quote['boarding_at']),
            arrival=datetime.fromisoformat(quote['dropping_at']),
            observed_at=datetime.fromisoformat(quote['observed_at']),
            fare_paise=quote['fare_paise'], data_mode='PROVIDER_QUOTE',
            availability_status='UNCONFIRMED',
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise PreviewError('Malformed AbhiBus quote') from exc


def compare_previews(options: Iterable[OptionPreview], *, priority: str = 'CHEAPEST') -> list[OptionPreview]:
    """Sort individual previews, not connected itineraries or bookable routes."""
    if priority not in ('CHEAPEST', 'FASTEST'):
        raise PreviewError('Priority must be CHEAPEST or FASTEST')
    options = list(options)
    if any(not isinstance(o, OptionPreview) for o in options):
        raise PreviewError('Invalid option')
    def duration(o):
        return (o.arrival - o.departure).total_seconds()
    if priority == 'CHEAPEST':
        return sorted(options, key=lambda o: (o.fare_paise, duration(o), o.service_id))
    return sorted(options, key=lambda o: (duration(o), o.fare_paise, o.service_id))


def preview_connection(first: OptionPreview, second: OptionPreview, *,
                       minimum_transfer_minutes: int = 45) -> dict:
    """Same named stop only; no inferred walking or station-to-station transfer."""
    if not isinstance(first, OptionPreview) or not isinstance(second, OptionPreview):
        raise PreviewError('Invalid preview')
    if type(minimum_transfer_minutes) is not int or minimum_transfer_minutes < 0:
        raise PreviewError('Invalid transfer allowance')
    same_stop = first.destination_stop.strip().casefold() == second.origin_stop.strip().casefold()
    sufficient = second.departure >= first.arrival + timedelta(minutes=minimum_transfer_minutes)
    return {
        'connection_plausible': same_stop and sufficient,
        'same_named_stop': same_stop,
        'time_sufficient': sufficient,
        'transfer_minutes': int((second.departure - first.arrival).total_seconds() // 60),
        'verified_itinerary': False,
        'note': 'Preliminary stop/time check only; does not establish terminal identity, availability, or booking feasibility.'
    }
