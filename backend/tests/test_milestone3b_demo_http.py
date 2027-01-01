"""Opt-in HTTP demo smoke test, isolated subprocess; no external API calls."""
import os
import subprocess
import sys


def test_synthetic_demo_is_opt_in_and_reuses_v2():
    code = """from fastapi.testclient import TestClient
from routewise.api.main import app
client=TestClient(app)
r=client.post('/api/v1/demo/search-v2',json={
 'origin':'Delhi','destination':'Bengaluru','departure_date':'2027-01-20',
 'priority':'CHEAPEST','allowed_modes':['TRAIN','BUS','FLIGHT'],'max_transfers':2})
assert r.status_code==200,(r.status_code,r.text)
data=r.json()
assert data['data_mode']=='SYNTHETIC'
assert data['live_verified'] is False and data['booking_guaranteed'] is False
assert data['routes'],data
route=data['routes'][0]
assert route['total_fare_paise']==565000,route
assert [x['mode'] for x in route['legs']]==['TRAIN','BUS','FLIGHT']
assert all(x['data_mode']=='SYNTHETIC' and x['provider']=='SYNTHETIC_DEMO' for x in route['legs'])
assert len([x for x in route['local_transfers'] if x])==2
"""
    env=dict(os.environ)
    env['ROUTEWISE_DEV_SYNTHETIC_DEMO']='1'
    proc=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,text=True,timeout=30)
    assert proc.returncode==0,proc.stdout+'\n'+proc.stderr
