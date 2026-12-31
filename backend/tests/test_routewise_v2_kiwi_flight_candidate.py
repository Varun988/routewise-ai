"""Offline V2 Kiwi topology-hint regression tests."""
import json
import pytest
from routewise_v2_kiwi_flight_candidate import build


def seed(tmp_path):
    path=tmp_path/'seed.json'
    path.write_text(json.dumps({'version':'seed','stops':[
        {'stop_id':'air:BLR','city':'Bengaluru','mode':'FLIGHT','provider_code':'BLR','label':'Bengaluru Airport'},
        {'stop_id':'air:DEL','city':'Delhi','mode':'FLIGHT','provider_code':'DEL','label':'Delhi Airport'}],
        'edges':[],'transfers':[]}))
    return path


def test_quote_evidence_is_not_verified_and_source_unchanged(tmp_path):
    src=seed(tmp_path);out=tmp_path/'new.json';before=src.read_bytes()
    result=build(src,out)
    data=json.loads(out.read_text())
    evidence=json.loads((tmp_path/'new.provenance.json').read_text())
    assert result['added_flight_hints']==1
    assert data['edges']==[{'origin':'Bengaluru','destination':'Delhi','mode':'FLIGHT',
                            'estimated_fare_paise':1010100,'estimated_duration_minutes':175}]
    assert evidence['quote']['observed_at'] is None
    assert evidence['quote']['verified'] is False
    assert evidence['valid_for_other_dates'] is False
    assert src.read_bytes()==before
    with pytest.raises(FileExistsError):build(src,out)


def test_missing_airport_mapping_fails_closed(tmp_path):
    src=seed(tmp_path);data=json.loads(src.read_text());data['stops'].pop();src.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='airport mapping'):
        build(src,tmp_path/'new.json')
    assert not (tmp_path/'new.json').exists()
