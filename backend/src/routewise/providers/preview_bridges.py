"""Strict bridges from existing validated rail/AbhiBus records to OptionPreview.

No network calls. No parsing arbitrary AbhiBus search text. All results remain
unverified, non-bookable previews. RailComparison incompleteness is preserved.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import re
from ..multimodal import Mode
from ..option_previews import OptionPreview
from .rail_leg import RailLeg
from .rail_compare import RailComparison
from .abhibus_quote import BusSeatQuote

IST = ZoneInfo('Asia/Kolkata')
_AVAILABLE = re.compile(r'^AVAILABLE[- /]0*[1-9][0-9]*$', re.I)
_RAC = re.compile(r'^RAC(?:[ /-]*[0-9]+)(?:/RAC[0-9]+)?$', re.I)

class PreviewBridgeError(ValueError):
    pass


def _observed(value):
    if value is None:
        return datetime.now(timezone.utc)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise PreviewBridgeError('Timezone-aware observation required')
    return value


def _ist(value):
    if not isinstance(value, datetime):
        raise PreviewBridgeError('Datetime required')
    # RailLeg's naive times represent Indian local wall-clock time by contract.
    return value.replace(tzinfo=IST) if value.tzinfo is None else value.astimezone(IST)


def rail_leg_to_preview(leg: RailLeg, *, observed_at=None, allow_indicative_fares=False):
    if not isinstance(leg, RailLeg):
        raise PreviewBridgeError('Validated RailLeg required')
    if type(allow_indicative_fares) is not bool:
        raise PreviewBridgeError('Invalid indicative fare policy')
    if leg.availability_cached or (leg.fare_cached and not allow_indicative_fares):
        raise PreviewBridgeError('Stale rail fare or availability')
    if _AVAILABLE.fullmatch(leg.status):
        availability = 'AVAILABLE'
    elif _RAC.fullmatch(leg.status):
        availability = 'RAC'
    else:
        raise PreviewBridgeError('Rail availability is not eligible')
    departure, arrival = _ist(leg.depart), _ist(leg.arrive)
    if arrival <= departure or type(leg.fare_inr) is not int or leg.fare_inr <= 0:
        raise PreviewBridgeError('Invalid rail time or fare')
    return OptionPreview(
        mode=Mode.TRAIN, provider='IRCTC_DEV',
        service_id=leg.train_number + ':' + leg.travel_class + ':' + leg.quota,
        origin_stop=leg.origin, destination_stop=leg.destination,
        departure=departure, arrival=arrival, fare_paise=leg.fare_inr * 100,
        observed_at=_observed(observed_at), availability_status=availability,
        data_mode=('RAIL_INDICATIVE_FARE' if leg.fare_cached else 'RAIL_VALIDATED_UNVERIFIED'),
        verified=False, booking_guaranteed=False)


@dataclass(frozen=True)
class RailPreviewBatch:
    previews: tuple[OptionPreview, ...]
    incomplete: bool
    rejected: tuple
    executed: int


def rail_comparison_to_previews(comparison: RailComparison, *, observed_at=None, allow_indicative_fares=False):
    if not isinstance(comparison, RailComparison):
        raise PreviewBridgeError('RailComparison required')
    previews=[]
    rejected=list(comparison.rejected)
    for leg in comparison.journeys:
        try:
            previews.append(rail_leg_to_preview(leg, observed_at=observed_at,
                                               allow_indicative_fares=allow_indicative_fares))
        except PreviewBridgeError:
            rejected.append((getattr(leg,'train_number','unknown'),'preview validation failed'))
    return RailPreviewBatch(tuple(previews), comparison.incomplete or bool(rejected),
                            tuple(rejected), comparison.executed)


def bus_seat_quote_to_preview(quote: BusSeatQuote, *, origin_city, destination_city,
                              observed_at=None):
    if not isinstance(quote, BusSeatQuote):
        raise PreviewBridgeError('Validated BusSeatQuote required')
    if any(not isinstance(x,str) or not x.strip() for x in (origin_city,destination_city)):
        raise PreviewBridgeError('Explicit origin and destination cities required')
    if origin_city.strip().casefold() == destination_city.strip().casefold():
        raise PreviewBridgeError('Identical cities')
    if quote.live_verified or quote.booking_guaranteed or not quote.taxes_included:
        raise PreviewBridgeError('Unsupported quote verification or taxes')
    if type(quote.fare_paise) is not int or quote.fare_paise <= 0:
        raise PreviewBridgeError('Invalid quoted fare')
    departure, arrival = _ist(quote.boarding_at), _ist(quote.dropping_at)
    if departure.date() != quote.travel_date or arrival <= departure:
        raise PreviewBridgeError('Invalid bus journey timing')
    # Stop names alone are not globally unique. City-prefix avoids accidental
    # cross-city matching; transfers to rail/airports must be explicit.
    return OptionPreview(
        mode=Mode.BUS, provider='ABHIBUS_MCP',
        service_id=quote.bus_ref + ':seat:' + quote.seat,
        origin_stop=origin_city.strip() + '::' + quote.boarding_point,
        destination_stop=destination_city.strip() + '::' + quote.dropping_point,
        departure=departure, arrival=arrival, fare_paise=quote.fare_paise,
        observed_at=_observed(observed_at), availability_status='UNCONFIRMED',
        data_mode='SEAT_QUOTE_UNVERIFIED', verified=False, booking_guaranteed=False)
