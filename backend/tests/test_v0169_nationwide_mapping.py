"""v0.16.9 evidence mapping tests; no provider calls."""
import sqlite3
import pytest
from routewise.nationwide_mapping_review import verify_stop, suggest_city


def test_exact_rail_and_airport_evidence(tmp_path):
    rail = sqlite3.connect(':memory:')
    air = sqlite3.connect(':memory:')
    rail.execute('CREATE TABLE stations (code TEXT,name TEXT,state TEXT)')
    rail.execute("INSERT INTO stations VALUES ('SBC','KSR Bengaluru','KA')")
    air.execute('CREATE TABLE airports (iata TEXT,name TEXT,municipality TEXT)')
    air.execute("INSERT INTO airports VALUES ('BLR','Kempegowda','Bengaluru')")
    air.execute('CREATE TABLE bus_stops (feed TEXT,stop_id TEXT,name TEXT)')
    r={'stop_id':'rail:SBC','city':'Bengaluru','mode':'TRAIN','provider_code':'SBC',
       'label':'KSR Bengaluru','reviewed':True,'evidence':{'station_code':'SBC'}}
    assert verify_stop(r,rail,air)['provider_code']=='SBC'
    f={'stop_id':'air:BLR','city':'Bengaluru','mode':'FLIGHT','provider_code':'BLR',
       'label':'Kempegowda','reviewed':True,'evidence':{'iata':'BLR'}}
    assert verify_stop(f,rail,air)['provider_code']=='BLR'
    f['evidence']={'iata':'BOM'}
    with pytest.raises(ValueError):verify_stop(f,rail,air)
    r['reviewed']=False
    with pytest.raises(ValueError):verify_stop(r,rail,air)
    rail.close();air.close()


def test_bus_requires_reviewed_point_mapping():
    rail=sqlite3.connect(':memory:');air=sqlite3.connect(':memory:')
    air.execute('CREATE TABLE bus_stops (feed TEXT,stop_id TEXT,name TEXT)')
    air.execute("INSERT INTO bus_stops VALUES ('feed1','s1','Stop 1')")
    b={'stop_id':'bus:1','city':'Mumbai','mode':'BUS','provider_code':'reviewed-point',
       'label':'Stop 1','reviewed':True,'evidence':{'feed':'feed1','stop_id':'s1'}}
    with pytest.raises(ValueError):verify_stop(b,rail,air)
    assert verify_stop(b,rail,air,{'point_mappings':[{'city':'Mumbai','stop_id':'bus:1'}]})['mode']=='BUS'
    rail.close();air.close()
