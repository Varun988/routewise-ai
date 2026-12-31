import json
import pytest
from routewise_v2_hyd_flight_candidate import build


def test_no_airport_mapping_fails_closed(tmp_path):
    src=tmp_path/'src.json'
    src.write_text(json.dumps({'version':'seed','stops':[],'edges':[],'transfers':[]}))
    with pytest.raises(ValueError,match='HYD airport'):
        build(src,tmp_path/'out.json',tmp_path/'evidence.json')
    assert not (tmp_path/'out.json').exists()


def test_no_overwrite(tmp_path):
    src=tmp_path/'src.json';out=tmp_path/'out.json'
    src.write_text('{}');out.write_text('existing')
    with pytest.raises(FileExistsError):
        build(src,out,tmp_path/'evidence.json')
    assert out.read_text()=='existing'
