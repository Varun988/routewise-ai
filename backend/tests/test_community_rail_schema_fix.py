from datetime import date
from routewise.community_rail_discovery import discover_community_trains

def record(days, *, origin_day=2):
    return {'trainNumber':'12345','runningDays':days,'completeOrderedRoute':[
        {'stationCode':'BCT','sequence':1,'journeyDay':1},
        {'stationCode':'ADI','sequence':2,'journeyDay':origin_day},
        {'stationCode':'NDLS','sequence':3,'journeyDay':3}]}

def test_actual_schema_and_through_train_service_day():
    # Jan 5 2027 is Tuesday; boarding on day 2 implies Monday service origin.
    days={x:False for x in ('MON','TUE','WED','THU','FRI','SAT','SUN')}
    days['MON']=True
    result=discover_community_trains([record(days)],origin='ADI',destination='NDLS',journey_date=date(2027,1,5))
    assert len(result.candidates)==1
    assert result.candidates[0].origin_index==1
    assert not result.live_verified

def test_bad_sequence_and_journey_day_rejected():
    days={x:True for x in ('MON','TUE','WED','THU','FRI','SAT','SUN')}
    bad=record(days)
    bad['completeOrderedRoute'][1]['sequence']=5
    result=discover_community_trains([bad],origin='ADI',destination='NDLS',journey_date=date(2027,1,5))
    assert not result.candidates
    assert dict(result.rejected_counts)['INVALID_ROUTE']==1

def test_wrong_service_day_rejected():
    days={x:False for x in ('MON','TUE','WED','THU','FRI','SAT','SUN')}
    days['TUE']=True
    result=discover_community_trains([record(days)],origin='ADI',destination='NDLS',journey_date=date(2027,1,5))
    assert not result.candidates
    assert dict(result.rejected_counts)['NOT_RUNNING_ON_DATE']==1
