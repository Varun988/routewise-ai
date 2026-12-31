"""Offline v2 API end-to-end: train -> bus -> flight and exact transfers.

All fares, schedules and stop mappings are SYNTHETIC TEST FIXTURES.
No real provider calls or booking.
"""
from datetime import date, datetime, timedelta, timezone
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routewise.api.v2 import router, V2Config
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import Stop, LocationRegistry
from routewise.transfer_feasibility import LocalTransfer
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.bus_v2_binding import with_validated_bus_search

IST=timezone(timedelta(hours=5,minutes=30))
D=date(2027,1,20)
def at(day,hour,minute=0):
    return datetime(2027,1,day,hour,minute,tzinfo=IST)

def config(*, transfers=True, late_bus=False):
    stops=[
        Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi'),
        Stop('rail:ADI','Ahmedabad','TRAIN','ADI','Ahmedabad Junction'),
        Stop('bus:AMD:PALDI','Ahmedabad','BUS','AMD_PALDI','Paldi'),
        Stop('bus:BOM:BORIVALI','Mumbai','BUS','BOM_BORIVALI','Borivali'),
        Stop('air:BOM','Mumbai','FLIGHT','BOM','Mumbai Airport'),
        Stop('air:BLR','Bengaluru','FLIGHT','BLR','Bengaluru Airport')]
    links=[LocalTransfer('rail:ADI','bus:AMD:PALDI',30,15000),
           LocalTransfer('bus:BOM:BORIVALI','air:BOM',60,30000)] if transfers else []
    registry=LocationRegistry('test',stops,transfers=links)
    edges=(NetworkEdge('Delhi','Ahmedabad','TRAIN',100000,360),
           NetworkEdge('Ahmedabad','Mumbai','BUS',120000,420),
           NetworkEdge('Mumbai','Bengaluru','FLIGHT',300000,120))
    guard=ProviderGuard({'rail':GuardPolicy(),'bus':GuardPolicy(),'kiwi':GuardPolicy()},enabled=True)
    def rail_search(**kw):
        return [OptionPreview(Mode.TRAIN,'IRCTC_DEV','TRAIN1:3A:GN','NDLS','ADI',
                              at(20,6),at(20,12),100000,at(19,10),
                              availability_status='AVAILABLE',data_mode='RAIL_VALIDATED_UNVERIFIED')]
    def bus_search(**kw):
        depart=at(20,12,30) if late_bus else at(20,15)
        return [OptionPreview(Mode.BUS,'ABHIBUS_MCP','BUS1:seat:3',
                              'Ahmedabad::Paldi','Mumbai::Borivali',
                              depart,at(20,22),120000,at(19,10),
                              availability_status='UNCONFIRMED',data_mode='SEAT_QUOTE_UNVERIFIED')]
    def flight_search(**kw):
        return [OptionPreview(Mode.FLIGHT,'KIWI_MCP','FLIGHT1','BOM','BLR',
                              at(21,5),at(21,7),300000,at(19,10),
                              availability_status='UNCONFIRMED')]
    cfg=V2Config(edges,registry,guard,flight_search=flight_search,rail_search=rail_search)
    return with_validated_bus_search(cfg,bus_search,{
        ('Ahmedabad','Paldi'):'bus:AMD:PALDI',
        ('Mumbai','Borivali'):'bus:BOM:BORIVALI'})

def call(cfg):
    app=FastAPI()
    app.include_router(router)
    app.state.routewise_v2=cfg
    return TestClient(app).post('/api/v1/search-v2',json={
        'origin':'Delhi','destination':'Bengaluru',
        'departure_date':D.isoformat(),'max_transfers':2,'priority':'CHEAPEST'})

def test_three_mode_api_with_exact_transfers():
    response=call(config())
    assert response.status_code==200,response.text
    routes=response.json()['routes']
    assert routes,response.json()
    route=routes[0]
    assert [x['mode'] for x in route['legs']]==['TRAIN','BUS','FLIGHT']
    assert route['total_fare_paise']==565000
    assert route['legs'][1]['origin_stop']=='bus:AMD:PALDI'
    assert route['legs'][1]['destination_stop']=='bus:BOM:BORIVALI'
    assert len([t for t in route['local_transfers'] if t])==2
    assert response.json()['booking_guaranteed'] is False

def test_missing_transfer_never_invents_connection():
    response=call(config(transfers=False))
    assert response.status_code==200,response.text
    assert response.json()['routes']==[]

def test_tight_connection_rejected():
    response=call(config(late_bus=True))
    assert response.status_code==200,response.text
    assert response.json()['routes']==[]
