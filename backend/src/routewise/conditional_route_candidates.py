"""Bounded conditional two-leg suggestions from already normalized inventory.

Never invents a transfer, adds a provider call, or marks unknown travel feasible.
Not a replacement for the existing deterministic route constructor.
"""
from .journey_preferences import TravelPreferences, _acceptable
from .location_registry import LocationRegistry, LocationResolutionError
from .option_previews import OptionPreview
from .self_managed_transfer import assess_itinerary


def _leg_json(x):
    return {'mode':x.mode.value,'provider':x.provider,'service_id':x.service_id,
            'origin_stop':x.origin_stop,'destination_stop':x.destination_stop,
            'departure':x.departure.isoformat(),'arrival':x.arrival.isoformat(),
            'fare_paise':x.fare_paise,'availability':x.availability_status,
            'data_mode':x.data_mode,'observed_at':x.observed_at.isoformat()}


# Policy screening allowance, NOT a measured road travel time.
# Actual self-managed travel duration and fare remain unverified.
MIN_UNVERIFIED_LOCAL_TRAVEL_ALLOWANCE_MINUTES = 60


def passes_self_managed_safety_screen(connections, *, allowance_minutes=MIN_UNVERIFIED_LOCAL_TRAVEL_ALLOWANCE_MINUTES):
    if type(allowance_minutes) is not int or not 1 <= allowance_minutes <= 1440:
        raise ValueError('Invalid self-managed allowance')
    if not isinstance(connections, (tuple, list)) or not connections:
        return False
    for check in connections:
        if not isinstance(check, dict):
            return False
        reasons = check.get('reasons')
        gap = check.get('connection_gap_minutes')
        required = check.get('minimum_known_buffer_minutes')
        if not isinstance(reasons, (tuple, list)) or 'EXPLICIT_LOCAL_TRANSFER_REQUIRED' not in reasons:
            return False
        if any(r != 'EXPLICIT_LOCAL_TRANSFER_REQUIRED' for r in reasons):
            return False
        if (type(gap) not in (int, float) or type(required) is not int
                or not 0 <= required <= 10080 or not 0 <= gap <= 10080):
            return False
        if gap - required < allowance_minutes:
            return False
    return True


def conditional_two_leg_candidates(inventory,registry,starts,ends,preferences,*,limit=10,max_pairs=2000):
    if not isinstance(registry,LocationRegistry) or not isinstance(preferences,TravelPreferences):
        raise ValueError('Validated registry and preferences required')
    if type(limit) is not int or not 1<=limit<=10 or type(max_pairs) is not int or not 1<=max_pairs<=10000:
        raise ValueError('Invalid candidate bounds')
    if preferences.max_transfers<1:
        return ()
    inventory=tuple(inventory)
    if any(not isinstance(x,OptionPreview) for x in inventory):
        raise ValueError('Normalized inventory required')
    allowed=[x for x in inventory if _acceptable(x,preferences)]
    first=[x for x in allowed if x.origin_stop in starts]
    last=[x for x in allowed if x.destination_stop in ends]
    candidates=[];seen=set();considered=0
    for a in first:
        for b in last:
            if considered>=max_pairs:
                break
            considered+=1
            if a is b or a.arrival>=b.departure:
                continue
            if a.destination_stop==b.origin_stop:
                continue  # Same-terminal journeys remain owned by existing constructor.
            try:
                city_a=registry.stop(a.destination_stop).city.casefold()
                city_b=registry.stop(b.origin_stop).city.casefold()
                source_city=registry.stop(a.origin_stop).city.casefold()
                target_city=registry.stop(b.destination_stop).city.casefold()
            except LocationResolutionError:
                continue
            if city_a!=city_b or city_a in (source_city,target_city):
                continue
            if preferences.arrive_by is not None and b.arrival>preferences.arrive_by:
                continue
            if preferences.max_fare_paise is not None:
                continue  # Unknown transfer cost cannot satisfy a hard budget.
            report=assess_itinerary((a,b))
            if report['status']!='CONDITIONAL_SELF_MANAGED':
                continue
            if not passes_self_managed_safety_screen(report['connections']):
                continue
            if preferences.max_duration_minutes is not None and report['duration_minutes']>preferences.max_duration_minutes:
                continue
            key=(a.service_id,a.departure,b.service_id,b.departure)
            if key in seen:
                continue
            seen.add(key)
            candidates.append({
                'status':'CONDITIONAL_SELF_MANAGED',
                'schedule_feasible':False,'verified_itinerary':False,
                'booking_guaranteed':False,'total_fare_is_complete':False,
                'known_leg_fare_paise':report['known_leg_fare_paise'],
                'duration_minutes':report['duration_minutes'],
                'transfers':1,'local_transfer_required':True,
                'local_transfer_time_verified':False,
                'local_transfer_fare_included':False,
                'connections':report['connections'],
                'legs':[_leg_json(a),_leg_json(b)],
                'note':'Self-managed terminal change; time and fare are unknown. Not a verified feasible itinerary.'})
        if considered>=max_pairs:
            break
    if preferences.priority=='CHEAPEST':
        candidates.sort(key=lambda x:(x['known_leg_fare_paise'],x['duration_minutes']))
    else:
        candidates.sort(key=lambda x:(x['duration_minutes'],x['known_leg_fare_paise']))
    return tuple(candidates[:limit])
