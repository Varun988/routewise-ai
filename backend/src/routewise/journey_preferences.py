"""Deterministic travel preference filtering over unverified route previews.

This does not assert inventory availability or optimality across missing options.
"""
from dataclasses import dataclass
from datetime import datetime
from .multimodal import Mode
from .route_construction import CandidateRoute, construct_routes
from .transfer_feasibility import TransferPolicy, LocalTransfer
from .option_previews import OptionPreview

class PreferenceError(ValueError):
    pass

@dataclass(frozen=True)
class TravelPreferences:
    priority: str = 'CHEAPEST'
    max_fare_paise: int | None = None
    max_duration_minutes: int | None = None
    max_transfers: int = 2
    allowed_modes: frozenset[Mode] = frozenset(Mode)
    allow_rac: bool = False
    allow_unknown_availability: bool = True
    arrive_by: datetime | None = None

    def __post_init__(self):
        if self.priority not in ('CHEAPEST','FASTEST'):
            raise PreferenceError('Unsupported priority')
        if self.max_fare_paise is not None and (type(self.max_fare_paise) is not int or self.max_fare_paise < 0):
            raise PreferenceError('Invalid budget in paise')
        if self.max_duration_minutes is not None and (type(self.max_duration_minutes) is not int or self.max_duration_minutes <= 0):
            raise PreferenceError('Invalid duration')
        if type(self.max_transfers) is not int or not 0 <= self.max_transfers <= 3:
            raise PreferenceError('Invalid transfer count')
        if not isinstance(self.allowed_modes, frozenset) or not self.allowed_modes or any(not isinstance(x,Mode) for x in self.allowed_modes):
            raise PreferenceError('Invalid allowed modes')
        if type(self.allow_rac) is not bool or type(self.allow_unknown_availability) is not bool:
            raise PreferenceError('Invalid availability policy')
        if self.arrive_by is not None and (not isinstance(self.arrive_by,datetime) or self.arrive_by.tzinfo is None or self.arrive_by.utcoffset() is None):
            raise PreferenceError('Arrival deadline must be timezone-aware')


def _acceptable(leg: OptionPreview, prefs: TravelPreferences) -> bool:
    if leg.mode not in prefs.allowed_modes:
        return False
    state = leg.availability_status.upper().strip()
    if state in ('WAITLIST','WL','UNAVAILABLE','SOLD_OUT','CANCELLED'):
        return False
    if state == 'RAC' and (leg.mode != Mode.TRAIN or not prefs.allow_rac):
        return False
    if state in ('UNKNOWN','UNCONFIRMED') and not prefs.allow_unknown_availability:
        return False
    # Other unrecognized statuses are not evidence of confirmed availability.
    if state not in ('CONFIRMED','AVAILABLE','RAC','UNKNOWN','UNCONFIRMED'):
        return False
    return True


def filter_ranked_routes(routes, preferences: TravelPreferences) -> list[CandidateRoute]:
    if not isinstance(preferences,TravelPreferences):
        raise PreferenceError('TravelPreferences required')
    result=[]
    for route in routes:
        if not isinstance(route,CandidateRoute):
            raise PreferenceError('Invalid route')
        if not route.schedule_feasible or len(route.legs)-1 > preferences.max_transfers:
            continue
        if not all(_acceptable(leg,preferences) for leg in route.legs):
            continue
        if preferences.max_fare_paise is not None and route.total_fare_paise > preferences.max_fare_paise:
            continue
        if preferences.max_duration_minutes is not None and route.duration_minutes > preferences.max_duration_minutes:
            continue
        if preferences.arrive_by is not None and route.legs[-1].arrival > preferences.arrive_by:
            continue
        result.append(route)
    if preferences.priority == 'CHEAPEST':
        result.sort(key=lambda r:(r.total_fare_paise,r.duration_minutes,len(r.legs)))
    else:
        result.sort(key=lambda r:(r.duration_minutes,r.total_fare_paise,len(r.legs)))
    return result


def search_previews(candidates, *, origin_stop, destination_stop, preferences=None,
                    local_transfers=(), max_results=10, policy=None):
    """Build candidates, then apply preferences. Bounded enumeration; not global optimality."""
    if preferences is None:
        preferences=TravelPreferences()
    if not isinstance(preferences,TravelPreferences):
        raise PreferenceError('Invalid preferences')
    # Filter unusable inventory before path construction. This also reduces work.
    candidates=tuple(candidates)
    if any(not isinstance(c,OptionPreview) for c in candidates):
        raise PreferenceError('Invalid candidate inventory')
    candidates=[c for c in candidates if _acceptable(c,preferences)]
    routes=construct_routes(candidates,origin_stop=origin_stop,destination_stop=destination_stop,
        local_transfers=local_transfers,priority=preferences.priority,
        max_legs=preferences.max_transfers+1,max_results=50,policy=policy)
    return filter_ranked_routes(routes,preferences)[:max_results]
