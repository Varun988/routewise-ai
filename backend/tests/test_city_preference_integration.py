"""Offline city preferences integration contract, synthetic inventory only."""
from datetime import datetime, timedelta, timezone
from routewise.city_level_recommendations import build_preferred_city_candidates
from routewise.journey_preferences import TravelPreferences
from routewise.location_registry import Stop, LocationRegistry
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

IST = timezone(timedelta(hours=5, minutes=30))
T = datetime(2027, 1, 5, 8, tzinfo=IST)
REG = LocationRegistry('city-pref-test', (
    Stop('air:BLR', 'Bengaluru', 'FLIGHT', 'BLR', 'Bengaluru airport'),
    Stop('air:BOM', 'Mumbai', 'FLIGHT', 'BOM', 'Mumbai airport'),
    Stop('rail:MMCT', 'Mumbai', 'TRAIN', 'MMCT', 'Mumbai rail'),
    Stop('rail:NDLS', 'Delhi', 'TRAIN', 'NDLS', 'Delhi rail'),
    Stop('rail:SBC', 'Bengaluru', 'TRAIN', 'SBC', 'Bengaluru rail'),
))

def leg(mode, service, a, b, start, end, fare, state='AVAILABLE'):
    return OptionPreview(mode, 'SYNTHETIC', service, a, b, T+timedelta(hours=start),
                         T+timedelta(hours=end), fare, T, availability_status=state,
                         data_mode='SYNTHETIC_TEST')

def inventory():
    return (
        leg(Mode.TRAIN,'direct','rail:SBC','rail:NDLS',0,30,320000),
        leg(Mode.FLIGHT,'via-mumbai','air:BLR','air:BOM',0,2,90000),
        leg(Mode.TRAIN,'mumbai-delhi','rail:MMCT','rail:NDLS',7,27,110000),
        leg(Mode.TRAIN,'waitlist','rail:SBC','rail:NDLS',0,29,10000,'WAITLIST'),
        leg(Mode.TRAIN,'rac','rail:SBC','rail:NDLS',0,28,50000,'RAC'),
    )

def test_cheapest_city_candidate_excludes_local_cost_and_flags_transfer():
    result = build_preferred_city_candidates(inventory(), REG, 'Bengaluru','Delhi',
        preferences=TravelPreferences(allow_unknown_availability=False))
    assert result[0]['intercity_fare_paise'] == 200000
    assert result[0]['local_transport_included'] is False
    assert result[0]['local_transfer_may_be_required'] is True
    assert result[0]['connection_feasibility_verified'] is False
    assert result[0]['live_itinerary_verified'] is False

def test_duration_limit_excludes_slow_candidates():
    result = build_preferred_city_candidates(inventory(), REG, 'Bengaluru','Delhi',
        preferences=TravelPreferences(max_duration_minutes=24*60, allow_unknown_availability=False))
    assert result == ()

def test_rac_is_opt_in():
    default = build_preferred_city_candidates(inventory(), REG, 'Bengaluru','Delhi')
    opted = build_preferred_city_candidates(inventory(), REG, 'Bengaluru','Delhi',
        preferences=TravelPreferences(allow_rac=True))
    assert all(x['intercity_fare_paise'] != 50000 for x in default)
    assert opted[0]['intercity_fare_paise'] == 50000
