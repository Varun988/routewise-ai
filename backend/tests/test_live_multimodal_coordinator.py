'''Offline tests of the live inventory contract, no provider network calls.'''
from routewise.live_multimodal_coordinator import search_live_multimodal


def row(mode,a,b,dep,arr,terminal_a,terminal_b,fare='500',live=True):
    return {'mode':mode,'origin':a,'destination':b,'departure':dep,'arrival':arr,
            'departure_terminal':terminal_a,'arrival_terminal':terminal_b,
            'fare_inr':fare,'service_id':'TEST-ONLY','provider':'FAKE_TEST','verified_live':live}


def test_multimodal_connection_and_cost():
    calls=[]
    def train(a,b,d):
        calls.append(('TRAIN',a,b))
        return [row('TRAIN',a,b,'2027-01-05T08:00:00+05:30','2027-01-05T11:00:00+05:30','SBC','HYB',fare='300')] if (a,b)==('BLR','HYD') else []
    def flight(a,b,d):
        calls.append(('FLIGHT',a,b))
        return [row('FLIGHT',a,b,'2027-01-05T13:00:00+05:30','2027-01-05T15:00:00+05:30','HYB','DEL',fare='1200')] if (a,b)==('HYD','DEL') else []
    result=search_live_multimodal('BLR','DEL','2027-01-05',providers={'TRAIN':train,'FLIGHT':flight},via=['HYD'],allowed_modes=['TRAIN','FLIGHT'])
    assert len(result['journeys'])==1
    assert result['journeys'][0]['total_fare_inr']=='1500'
    assert result['journeys'][0]['duration_hours']==7
    assert result['provider_calls']==6
    assert len(calls)==6


def test_fail_closed_unverified_and_terminal_mismatch():
    def bad(a,b,d):
        if (a,b)==('A','B'):
            return [row('BUS',a,b,'2027-01-05T08:00:00+05:30','2027-01-05T10:00:00+05:30','A','B1')]
        if (a,b)==('B','C'):
            return [row('BUS',a,b,'2027-01-05T12:00:00+05:30','2027-01-05T14:00:00+05:30','B2','C')]
        return [row('BUS',a,b,'2027-01-05T08:00:00+05:30','2027-01-05T10:00:00+05:30','A','C',live=False)]
    result=search_live_multimodal('A','C','2027-01-05',providers={'BUS':bad},via=['B'],allowed_modes=['BUS'])
    assert result['journeys']==[]
    assert result['status']=='NO_VERIFIED_LIVE_JOURNEYS'


def test_guard_budget_and_provider_failure():
    calls=[]
    def fail(a,b,d):
        calls.append((a,b))
        raise RuntimeError('network unavailable')
    result=search_live_multimodal('A','C','2027-01-05',providers={'TRAIN':fail},via=['B'],allowed_modes=['TRAIN'],max_provider_calls=1)
    assert len(calls)==1
    assert result['provider_calls']==1
    assert len([x for x in result['issues'] if x['reason']=='SEARCH_CALL_BUDGET_EXHAUSTED'])==2
    assert result['journeys']==[]
