from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routewise.api.v2 import router, V2Config
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import Stop, LocationRegistry
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

D = date(2027,1,20)
T = datetime(2027,1,20,10,tzinfo=timezone(timedelta(hours=5,minutes=30)))

def app(config=None):
    a = FastAPI()
    a.include_router(router)
    if config is not None:
        a.state.routewise_v2 = config
    return TestClient(a)

def config():
    reg = LocationRegistry('v1',[
        Stop('air:DEL','Delhi','FLIGHT','DEL','Delhi airport'),
        Stop('air:BOM','Mumbai','FLIGHT','BOM','Mumbai airport')])
    guard = ProviderGuard({'kiwi':GuardPolicy()},enabled=True)
    def flight_search(**kw):
        return [OptionPreview(Mode.FLIGHT,'KIWI_MCP','F100','DEL','BOM',T,
                              T+timedelta(hours=2),300000,T-timedelta(hours=1),
                              availability_status='UNCONFIRMED')]
    return V2Config((NetworkEdge('Delhi','Mumbai','FLIGHT',300000,120),),
                    reg,guard,flight_search=flight_search)

def request(**extra):
    return {'origin':'Delhi','destination':'Mumbai','departure_date':D.isoformat(),**extra}

def test_disabled_without_configuration():
    r = app().post('/api/v1/search-v2',json=request())
    assert r.status_code == 503

def test_real_pipeline_with_injected_inventory():
    r = app(config()).post('/api/v1/search-v2',json=request())
    assert r.status_code == 200, r.text
    payload = r.json()
    assert payload['returned_count'] == 1
    assert payload['routes'][0]['legs'][0]['origin_stop'] == 'air:DEL'
    assert payload['routes'][0]['total_fare_paise'] == 300000
    assert payload['booking_guaranteed'] is False
    assert 'CITY_ACCESS_EGRESS_NOT_PRICED' in payload['warnings']

def test_invalid_priority_and_location():
    c = app(config())
    assert c.post('/api/v1/search-v2',json=request(priority='BAD')).status_code == 422
    assert c.post('/api/v1/search-v2',json=request(origin='Unknown')).status_code == 422
