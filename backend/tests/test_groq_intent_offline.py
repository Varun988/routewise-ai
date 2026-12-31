import json
import pytest
from routewise.groq_intent import GroqIntentResolver

def test_groq_offline_stub(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_GROQ_ENABLED','1')
    called=[]
    def fake(body):
        called.append(body)
        return {'choices':[{'message':{'content':json.dumps({'origin':'Bengaluru','destination':'Delhi','departure_date':'2027-01-05','priority':'FASTEST'})}}]}
    fields,missing=GroqIntentResolver(request_fn=fake)('Find a fast route')
    assert not missing and fields['priority']=='FASTEST' and len(called)==1

def test_groq_disabled(monkeypatch):
    monkeypatch.delenv('ROUTEWISE_GROQ_ENABLED',raising=False)
    with pytest.raises(RuntimeError): GroqIntentResolver(request_fn=lambda x:None)('hello')

def test_groq_rejects_hallucinated_fields(monkeypatch):
    monkeypatch.setenv('ROUTEWISE_GROQ_ENABLED','1')
    fake=lambda body:{'choices':[{'message':{'content':'{"fare_paise":100}'}}]}
    with pytest.raises(ValueError): GroqIntentResolver(request_fn=fake)('hello')
