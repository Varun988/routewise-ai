"""City-level candidate smoke test without provider calls."""
from types import SimpleNamespace
from datetime import datetime,timezone,timedelta
from routewise.city_level_recommendations import build_city_candidates

def test_city_candidate_requires_buffer_and_excludes_local_cost():
    now=datetime(2027,1,5,tzinfo=timezone.utc)
    stops={'a':SimpleNamespace(city='Bengaluru'),'b':SimpleNamespace(city='Mumbai'),
           'c':SimpleNamespace(city='Mumbai'),'d':SimpleNamespace(city='Delhi')}
    class Registry:
        def stop(self,name):
            if name not in stops:raise ValueError(123)
            return stops[name]
        def city(self,name):return name.casefold()
    mode=SimpleNamespace(value='TRAIN')
    p=SimpleNamespace(mode=mode,provider='rail',service_id='1',origin_stop='a',destination_stop='b',
       departure=now,arrival=now+timedelta(hours=8),fare_paise=100000,availability_status='AVAILABLE',data_mode='PROVIDER_QUOTE')
    q=SimpleNamespace(mode=mode,provider='rail',service_id='2',origin_stop='c',destination_stop='d',
       departure=now+timedelta(hours=13),arrival=now+timedelta(hours=22),fare_paise=200000,availability_status='AVAILABLE',data_mode='PROVIDER_QUOTE')
    out=build_city_candidates((p,q),Registry(),'Bengaluru','Delhi')
    assert len(out)==1
    assert out[0]['intercity_fare_paise']==300000
    assert out[0]['local_transfer_may_be_required'] is True
    assert out[0]['connection_feasibility_verified'] is False
