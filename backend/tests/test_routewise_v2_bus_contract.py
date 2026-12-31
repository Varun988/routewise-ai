import json
from pathlib import Path
from routewise_v2_bus_contract import audit


def test_bus_audit_read_only(tmp_path):
    root = tmp_path
    base = root / 'src/routewise'
    (base / 'api').mkdir(parents=True)
    (base / 'providers').mkdir(parents=True)
    (base / 'api/live_startup.py').write_text('def configure_live_v2(app):\n    x = "ROUTEWISE_REVIEWED_BUS_CONFIG"\n')
    (base / 'provider_adapters.py').write_text('def make_bus_search(compare, *, allow_rac=False):\n    pass\n')
    network = root / 'network.json'
    network.write_text(json.dumps({'stops':[{'mode':'BUS'}], 'edges':[]}))
    before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
    report = audit(root, {'ROUTEWISE_V2_CONFIG_PATH':str(network)})
    assert report['network_requests'] == 0
    assert report['provider_activation'] is False
    assert report['existing_bus_adapter'] is True
    assert report['v2_network']['bus_stops'] == 1
    assert report['reviewed_bus_config_exists'] is False
    assert {p: p.read_bytes() for p in root.rglob('*') if p.is_file()} == before


def test_missing_network_is_reported_not_assumed(tmp_path):
    base = tmp_path / 'src/routewise'
    (base / 'api').mkdir(parents=True)
    (base / 'api/live_startup.py').write_text('def configure_live_v2(app): pass')
    (base / 'provider_adapters.py').write_text('def make_bus_search(x): pass')
    result = audit(tmp_path, {'ROUTEWISE_V2_CONFIG_PATH':str(tmp_path / 'missing.json')})
    assert result['v2_network'] is None
    assert result['v2_network_read_error'] == 'FileNotFoundError'
