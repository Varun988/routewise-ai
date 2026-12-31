from datetime import date
from routewise.community_rail_discovery import discover_community_trains
import pytest

def row(number,route,days=None):
    return {'trainNumber':number,'completeOrderedRoute':[{'code':x} for x in route],
            'runningDays':days or {d:True for d in ('MON','TUE','WED','THU','FRI','SAT','SUN')}}

def test_through_train_and_direction():
    records=[row('12345',['BCT','ADI','NDLS']),row('23456',['NDLS','ADI','BCT'])]
    result=discover_community_trains(records,origin='ADI',destination='NDLS',journey_date=date(2027,1,5))
    assert [x.train_number for x in result.candidates]==['12345']
    assert result.candidates[0].origin_index==1
    assert not result.live_verified and not result.candidates[0].availability_verified

def test_running_day_exclusion():
    days={d:False for d in ('MON','TUE','WED','THU','FRI','SAT','SUN')}
    result=discover_community_trains([row('12345',['ADI','NDLS'],days)],origin='ADI',destination='NDLS',journey_date=date(2027,1,5))
    assert not result.candidates
    assert dict(result.rejected_counts)['NOT_RUNNING_ON_DATE']==1

def test_invalid_route_and_bounded_results():
    records=[row('12345',['ADI','ADI','NDLS']),row('23456',['ADI','NDLS']),row('34567',['ADI','NDLS'])]
    result=discover_community_trains(records,origin='ADI',destination='NDLS',journey_date=date(2027,1,5),max_candidates=1)
    assert len(result.candidates)==1 and result.truncated
    assert dict(result.rejected_counts)['INVALID_ROUTE']==1

def test_fail_closed_unknown_structure():
    records=[{'trainNumber':'12345','completeOrderedRoute':[{'name':'Ahmedabad'},{'name':'Delhi'}],
              'runningDays':{d:True for d in ('MON','TUE','WED','THU','FRI','SAT','SUN')}}]
    result=discover_community_trains(records,origin='ADI',destination='NDLS',journey_date=date(2027,1,5))
    assert not result.candidates
    with pytest.raises(ValueError):
        discover_community_trains(records,origin='ADI',destination='ADI',journey_date=date(2027,1,5))
