from unittest.mock import patch
from dataclasses import dataclass
from datetime import datetime, timezone
import pytest
import routewise.conditional_route_candidates as mod
from routewise.journey_preferences import TravelPreferences

class Registry:
    def stop(self, stop_id):
        city={'bus:BLR':'Bengaluru','bus:HYD':'Hyderabad',
              'air:HYD':'Hyderabad','air:DEL':'Delhi'}[stop_id]
        return type('Stop',(),{'city':city})()

@dataclass
class Preview:
    mode: object
    provider: str
    service_id: str
    origin_stop: str
    destination_stop: str
    departure: datetime
    arrival: datetime
    fare_paise: int
    availability_status: str='UNCONFIRMED'
    data_mode: str='PROVIDER_QUOTE'
    observed_at: datetime=datetime(2026,12,31,tzinfo=timezone.utc)

def test_conditional_two_leg_output_is_separate_and_unpriced():
    from routewise.multimodal import Mode
    a=Preview(Mode.BUS,'ABHIBUS_MCP','bus1','bus:BLR','bus:HYD',
              datetime.fromisoformat('2027-01-05T19:35:00+05:30'),
              datetime.fromisoformat('2027-01-06T07:30:00+05:30'),61800)
    b=Preview(Mode.FLIGHT,'KIWI_MCP','flight1','air:HYD','air:DEL',
              datetime.fromisoformat('2027-01-06T12:45:00+05:30'),
              datetime.fromisoformat('2027-01-06T15:05:00+05:30'),1042100)
    report={'status':'CONDITIONAL_SELF_MANAGED','known_leg_fare_paise':1103900,
            'duration_minutes':1160,'connections':[{'reasons':['EXPLICIT_LOCAL_TRANSFER_REQUIRED'],
                          'connection_gap_minutes':315.0,'minimum_known_buffer_minutes':160}]}
    with patch.object(mod,'LocationRegistry',Registry),patch.object(mod,'OptionPreview',Preview),patch.object(mod,'_acceptable',return_value=True),patch.object(mod,'assess_itinerary',return_value=report):
        found=mod.conditional_two_leg_candidates((a,b),Registry(),('bus:BLR',),('air:DEL',),TravelPreferences())
    assert len(found)==1
    assert found[0]['status']=='CONDITIONAL_SELF_MANAGED'
    assert found[0]['schedule_feasible'] is False
    assert found[0]['total_fare_is_complete'] is False
    assert found[0]['legs'][1]['departure'].startswith('2027-01-06')

def test_invalid_bounds_fail_closed():
    with patch.object(mod,'LocationRegistry',Registry):
        with pytest.raises(ValueError):
            mod.conditional_two_leg_candidates((),Registry(),(),(),TravelPreferences(),limit=0)
