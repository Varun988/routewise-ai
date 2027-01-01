import pytest
from pydantic import ValidationError
from routewise.agent_intent_schema import validate_intent

def base(**changes):
    x={'origin':'Bengaluru','destination':'Delhi','departure_date':'2027-01-05'}
    x.update(changes)
    return x

def test_valid_intent():
    intent, missing=validate_intent(base(max_transfers=3,max_results=10))
    assert not missing and intent['priority']=='CHEAPEST'

def test_partial_intent_requires_clarification():
    intent, missing=validate_intent({'origin':'Bengaluru'})
    assert missing==['destination','departure_date']

@pytest.mark.parametrize('changes', [
    {'max_transfers':4},{'max_results':11},{'max_fare_paise':-1},
    {'max_duration_minutes':0},{'allowed_modes':['CAR']},
    {'departure_date':'2027-02-30'}, {'arrive_by':'2027-01-05T09:00:00'},
    {'unrecognized':'value'}, {'allow_rac':'yes'}])
def test_reject_invalid_intent(changes):
    with pytest.raises((ValidationError,ValueError)):
        validate_intent(base(**changes))

def test_timezone_aware_arrival():
    intent,missing=validate_intent(base(arrive_by='2027-01-05T09:00:00+05:30'))
    assert not missing
