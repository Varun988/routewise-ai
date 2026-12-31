"""Offline tests for safe V2 multimodal configuration expansion."""
import json
from datetime import datetime, timezone
import pytest
from routewise_v2_multimodal_seed import build


def source(tmp_path):
    path=tmp_path/'original.json'
    path.write_text(json.dumps({'version':'original','stops':[
        {'stop_id':'rail:NDLS','city':'Delhi','mode':'TRAIN','provider_code':'NDLS','label':'New Delhi'},
        {'stop_id':'rail:ADI','city':'Ahmedabad','mode':'TRAIN','provider_code':'ADI','label':'Ahmedabad'}],
        'edges':[{'origin':'Delhi','destination':'Ahmedabad','mode':'TRAIN','estimated_fare_paise':55100,'estimated_duration_minutes':865}],
        'transfers':[]}))
    return path


def test_seed_adds_stops_but_not_fabricated_routes(tmp_path):
    original=source(tmp_path); output=tmp_path/'new.json'
    before=original.read_bytes()
    result=build(original,output)
    data=json.loads(output.read_text())
    assert result['stops']==10
    assert result['edges']==1
    assert result['new_provider_backed_edges']==0
    assert data['edges'][0]['origin']=='Delhi'
    assert original.read_bytes()==before
    with pytest.raises(FileExistsError): build(original,output)


def test_requires_fresh_reviewed_provider_evidence(tmp_path):
    original=source(tmp_path); output=tmp_path/'new.json'; evidence=tmp_path/'evidence.json'
    doc={'stops':[],'edges':[{'origin':'Bengaluru','destination':'Delhi','mode':'FLIGHT',
        'estimated_fare_paise':450000,'estimated_duration_minutes':180,
        'source':'KIWI_MCP','reviewed':False,'observed_at':'2027-01-01T00:00:00+05:30'}],
        'transfers':[]}
    evidence.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match='review'): build(original,output,evidence,now=datetime(2027,1,1,tzinfo=timezone.utc))
    assert not output.exists()
    doc['edges'][0]['reviewed']=True
    evidence.write_text(json.dumps(doc))
    result=build(original,output,evidence,now=datetime(2027,1,1,tzinfo=timezone.utc))
    assert result['new_provider_backed_edges']==1
    assert len(json.loads(output.read_text())['edges'])==2


def test_rejects_unknown_terminal_and_stale_evidence(tmp_path):
    original=source(tmp_path); output=tmp_path/'new.json'; evidence=tmp_path/'evidence.json'
    doc={'stops':[],'edges':[{'origin':'Bengaluru','destination':'Nowhere','mode':'FLIGHT',
        'estimated_fare_paise':100,'estimated_duration_minutes':30,
        'source':'KIWI_MCP','reviewed':True,'observed_at':'2027-01-01T00:00:00+00:00'}], 'transfers':[]}
    evidence.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match='unsupported city'): build(original,output,evidence,now=datetime(2027,1,1,tzinfo=timezone.utc))
    doc['edges'][0]['destination']='Delhi';doc['edges'][0]['observed_at']='2025-01-01T00:00:00+00:00'
    evidence.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match='stale'): build(original,output,evidence,now=datetime(2027,1,1,tzinfo=timezone.utc))
