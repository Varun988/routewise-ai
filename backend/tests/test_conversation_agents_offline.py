from datetime import date
from routewise.conversation_agents import interpret,explain,Sessions

def test_parse_and_refine():
    a,missing=interpret('Bangalore to Delhi on 2027-01-05 cheapest no waitlist')
    assert not missing and a['origin']=='Bengaluru' and a['allow_unknown_availability'] is False
    b,missing=interpret('fastest under 24 hours',a)
    assert not missing and b['priority']=='FASTEST' and b['max_duration_minutes']==1440

def test_missing_and_memory():
    a,missing=interpret('cheapest',today=date(2026,12,31))
    assert len(missing)==3
    s=Sessions(); key=s.save(None,a); assert s.read(key)==a
    assert 'not guaranteed' in explain({})
