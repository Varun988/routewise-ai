from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from routewise.api.v2 import V2Config, router
from routewise.bus_v2_binding import with_validated_bus_search
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import Stop, LocationRegistry
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

D = date(2027,1,20)
T = datetime(2027,1,20,10,tzinfo=timezone(timedelta(hours=5,minutes=30)))

def base(enabled=True):
    registry = LocationRegistry('v1', [
        Stop('bus:AMD:PALDI','Ahmedabad','BUS','AMD_PALDI','Paldi'),
        Stop('bus:BOM:BORIVALI','Mumbai','BUS','BOM_BORIVALI','Borivali')])
    return V2Config((NetworkEdge('Ahmedabad','Mumbai','BUS',120000,420),),
        registry, ProviderGuard({'bus':GuardPolicy()}, enabled=enabled))

def mappings():
    return {('Ahmedabad','Paldi'):'bus:AMD:PALDI',
            ('Mumbai','Borivali'):'bus:BOM:BORIVALI'}

def preview(origin='Ahmedabad::Paldi'):
    return OptionPreview(Mode.BUS,'ABHIBUS_MCP','BUS1:seat:A1',origin,
        'Mumbai::Borivali',T,T+timedelta(hours=7),120000,T,
        availability_status='UNCONFIRMED',data_mode='SEAT_QUOTE_UNVERIFIED')

def client(config):
    app=FastAPI()
    app.include_router(router)
    app.state.routewise_v2=config
    return TestClient(app)

def request():
    return {'origin':'Ahmedabad','destination':'Mumbai','departure_date':D.isoformat()}

def test_v2_api_uses_curated_bus_stop_identities():
    cfg=with_validated_bus_search(base(),lambda **kw:[preview()],mappings())
    response=client(cfg).post('/api/v1/search-v2',json=request())
    assert response.status_code==200,response.text
    payload=response.json()
    assert payload['returned_count']==1,payload
    leg=payload['routes'][0]['legs'][0]
    assert (leg['origin_stop'],leg['destination_stop'])==('bus:AMD:PALDI','bus:BOM:BORIVALI')
    assert leg['availability']=='UNCONFIRMED'
    assert payload['booking_guaranteed'] is False

def test_v2_unknown_bus_point_does_not_create_route():
    cfg=with_validated_bus_search(base(),lambda **kw:[preview('Ahmedabad::UNKNOWN')],mappings())
    response=client(cfg).post('/api/v1/search-v2',json=request())
    assert response.status_code==200,response.text
    assert response.json()['routes']==[]

def test_guard_stays_disabled_when_offline_config_is_disabled():
    cfg=with_validated_bus_search(base(False),lambda **kw:[preview()],mappings())
    assert cfg.guard.enabled is False
    response=client(cfg).post('/api/v1/search-v2',json=request())
    assert response.status_code==200
    assert response.json()['routes']==[]

def test_existing_bus_adapter_cannot_be_replaced():
    from dataclasses import replace
    cfg=replace(base(),bus_search=lambda **kw:())
    with pytest.raises(ValueError,match='replace'):
        with_validated_bus_search(cfg,lambda **kw:[preview()],mappings())
