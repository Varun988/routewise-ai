"""Agent intent contract aligned to V2Request. No provider execution here."""
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator

class AgentIntent(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    origin: str | None = Field(default=None, min_length=1, max_length=120)
    destination: str | None = Field(default=None, min_length=1, max_length=120)
    departure_date: str | None = None
    priority: str = 'CHEAPEST'
    allowed_modes: list[str] = Field(default_factory=lambda: ['TRAIN','BUS','FLIGHT'])
    max_transfers: int = Field(default=2, ge=0, le=3)
    max_results: int = Field(default=10, ge=1, le=10)
    max_duration_minutes: int | None = Field(default=None, gt=0)
    max_fare_paise: int | None = Field(default=None, ge=0)
    allow_rac: bool = False
    allow_unknown_availability: bool = True
    arrive_by: str | None = None

    @field_validator('departure_date')
    @classmethod
    def valid_date(cls, value):
        if value is not None:
            if not isinstance(value, str) or len(value)!=10 or date.fromisoformat(value).isoformat()!=value:
                raise ValueError('departure_date must be YYYY-MM-DD')
        return value

    @field_validator('priority')
    @classmethod
    def valid_priority(cls, value):
        if value not in ('CHEAPEST','FASTEST'):
            raise ValueError('priority must be CHEAPEST or FASTEST')
        return value

    @field_validator('allowed_modes')
    @classmethod
    def valid_modes(cls, value):
        if not value or any(x not in ('TRAIN','BUS','FLIGHT') for x in value):
            raise ValueError('Invalid allowed_modes')
        return list(dict.fromkeys(value))

    @field_validator('arrive_by')
    @classmethod
    def valid_arrival(cls, value):
        if value is not None:
            stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError('arrive_by requires timezone')
        return value

def validate_intent(fields, missing=None):
    """Validate complete or partial intent and recompute clarification fields."""
    if not isinstance(fields, dict):
        raise ValueError('Intent must be an object')
    intent=AgentIntent.model_validate(fields)
    data=intent.model_dump(exclude_none=True)
    if data.get('origin') and data.get('origin').casefold()==data.get('destination','').casefold():
        raise ValueError('Origin and destination must differ')
    needed=[k for k in ('origin','destination','departure_date') if not data.get(k)]
    return data, needed
