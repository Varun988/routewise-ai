"""Offline irctc.dev-compatible request and response contract.

No HTTP client or live calls. Never use this module to bypass provider terms.
The response normalizer deliberately fails closed for unfamiliar payloads.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any
from .models import RailQuery, RailQuote
from .availability import normalize_status
from .base import ProviderError

BASE_URL = 'https://api.irctc.dev'

@dataclass(frozen=True)
class RequestSpec:
    method: str
    path: str
    params: dict[str, str]


def _train_no(train_number: str) -> str:
    if not (len(train_number)==5 and train_number.isascii() and train_number.isdigit()):
        raise ValueError('Real train number must contain exactly five digits')
    return train_number


def search_spec(origin: str, destination: str, day: date) -> RequestSpec:
    if not origin or not destination or origin==destination:
        raise ValueError('Distinct station codes required')
    return RequestSpec('GET','/api/v1/trains/search',
                       {'from':origin,'to':destination,'date':day.isoformat()})


def schedule_spec(train_number: str) -> RequestSpec:
    return RequestSpec('GET',f'/api/v1/trains/{_train_no(train_number)}',{})


def fare_spec(query: RailQuery) -> RequestSpec:
    return RequestSpec('GET',f'/api/v1/trains/{_train_no(query.train_number)}/fare',
                       {'from':query.origin_station,'to':query.destination_station,
                        'class':query.travel_class,'quota':query.quota})


def availability_spec(query: RailQuery) -> RequestSpec:
    # Unlike train search, availability uses DD-MM-YYYY.
    day=date.fromisoformat(query.journey_date)
    return RequestSpec('GET',f'/api/v1/trains/{_train_no(query.train_number)}/availability',
                       {'from':query.origin_station,'to':query.destination_station,
                        'date':day.strftime('%d-%m-%Y'),
                        'class':query.travel_class,'quota':query.quota})


def normalize_quote(query: RailQuery, *, fare_payload: dict[str,Any],
                    availability_payload: dict[str,Any], fetched_at: datetime | None=None) -> RailQuote:
    """Normalize a *deliberately simplified* offline test contract.

    The exact live JSON schema has not been verified against a redacted response.
    Do not use this parser for production responses without schema mapping.
    """
    if not isinstance(fare_payload,dict) or not isinstance(availability_payload,dict):
        raise ProviderError('Malformed payload')
    # Contract requires explicit INR amount and raw status, not nested guesses.
    fare=fare_payload.get('fare_inr')
    status=availability_payload.get('status')
    if type(fare) is not int or fare<0:
        raise ProviderError('Explicit integer fare_inr required')
    if not isinstance(status,str) or not status.strip():
        raise ProviderError('Explicit availability status required')
    stamp=fetched_at or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        raise ProviderError('Timezone-aware fetched_at required')
    return RailQuote(query, fare, normalize_status(status), status,
                     'IRCTC_DEV_OFFLINE_CONTRACT',stamp,'MOCK')
