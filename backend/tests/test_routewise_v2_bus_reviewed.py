import json
import pytest
from routewise_v2_bus_reviewed import build


def test_unreviewed_evidence_rejected(tmp_path):
    seed=tmp_path/'seed.json';evidence=tmp_path/'evidence.json'
    seed.write_text(json.dumps({'version':'seed','stops':[],'edges':[],'transfers':[]}))
    evidence.write_text(json.dumps({'reviewed':False,'quotes':[]}))
    with pytest.raises(ValueError,match='reviewed'):
        build(seed,evidence,tmp_path/'out.json',tmp_path/'reviewed.json')
    assert not (tmp_path/'out.json').exists()


def test_no_implicit_quote_or_mapping(tmp_path):
    seed=tmp_path/'seed.json';evidence=tmp_path/'evidence.json'
    seed.write_text(json.dumps({'version':'seed','stops':[],'edges':[],'transfers':[]}))
    evidence.write_text(json.dumps({'reviewed':True,'quotes':[{'origin':'Bengaluru'}]}))
    with pytest.raises(ValueError,match='fields'):
        build(seed,evidence,tmp_path/'out.json',tmp_path/'reviewed.json')
    assert not (tmp_path/'out.json').exists()
