import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from routewise.api.v2 import router
from routewise.api.v2_config import load_v2_config, configure_v2_from_env, V2ConfigurationError


def config():
    return {'version':'v1','stops':[
        {'stop_id':'air:DEL','city':'Delhi','mode':'FLIGHT','provider_code':'DEL','label':'Delhi airport'},
        {'stop_id':'air:BOM','city':'Mumbai','mode':'FLIGHT','provider_code':'BOM','label':'Mumbai airport'}],
        'edges':[{'origin':'Delhi','destination':'Mumbai','mode':'FLIGHT',
                  'estimated_fare_paise':300000,'estimated_duration_minutes':120}],
        'transfers':[]}


def test_empty_v2_path_is_noop(monkeypatch):
    # Explicitly override backend/.env; deleting env var would expose its value.
    monkeypatch.setenv('ROUTEWISE_V2_CONFIG_PATH', '')
    app=FastAPI()
    assert configure_v2_from_env(app) is False
    assert not hasattr(app.state,'routewise_v2')


def test_load_and_http_no_inventory(tmp_path,monkeypatch):
    p=tmp_path/'network.json'
    p.write_text(json.dumps(config()))
    monkeypatch.setenv('ROUTEWISE_V2_CONFIG_PATH',str(p))
    app=FastAPI()
    app.include_router(router)
    assert configure_v2_from_env(app)
    assert not app.state.routewise_v2.guard.enabled
    response=TestClient(app).post('/api/v1/search-v2',json={
        'origin':'Delhi','destination':'Mumbai','departure_date':'2027-01-20'})
    assert response.status_code==200,response.text
    payload=response.json()
    assert payload['routes']==[] and not payload['booking_guaranteed']
    assert not payload['complete']


def test_unknown_city_rejected(tmp_path):
    d=config()
    d['edges'][0]['destination']='Unknown'
    p=tmp_path/'bad.json'
    p.write_text(json.dumps(d))
    with pytest.raises(V2ConfigurationError):
        load_v2_config(p)


def test_ambiguous_city_mode_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUTEWISE_MULTI_TERMINAL_ENABLED", "false")
    d=config()
    d['stops'].append({'stop_id':'air:ALT','city':'Delhi','mode':'FLIGHT',
                       'provider_code':'JAI','label':'Another airport'})
    p=tmp_path/'ambiguous.json'
    p.write_text(json.dumps(d))
    with pytest.raises(V2ConfigurationError):
        load_v2_config(p)


def test_unknown_fields_rejected(tmp_path):
    d=config()
    d['enable_live']=True
    p=tmp_path/'bad.json'
    p.write_text(json.dumps(d))
    with pytest.raises(V2ConfigurationError):
        load_v2_config(p)
