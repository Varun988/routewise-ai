from routewise.dynamic_multicity import discover_reviewed_multicity
import json
import pytest


def manifest(tmp_path):
    data = {'version':'reviewed-test', 'stops': [
      {'stop_id':'a','city':'Alpha','mode':'TRAIN','provider_code':'A','label':'A'},
      {'stop_id':'b','city':'Beta','mode':'TRAIN','provider_code':'B','label':'B'},
      {'stop_id':'c','city':'Gamma','mode':'TRAIN','provider_code':'C','label':'C'}],
      'edges': [
       {'origin':'Alpha','destination':'Beta','mode':'TRAIN','estimated_fare_paise':100,'estimated_duration_minutes':60},
       {'origin':'Beta','destination':'Gamma','mode':'TRAIN','estimated_fare_paise':100,'estimated_duration_minutes':60}]}
    path=tmp_path/'reviewed.json'
    path.write_text(json.dumps(data))
    return path


def test_multicity_path(tmp_path):
    result=discover_reviewed_multicity(manifest(tmp_path),'Alpha','Gamma')
    assert ('Alpha','Beta','Gamma') in result.city_paths
    assert result.complete is False


def test_missing_coverage_not_invented(tmp_path):
    result=discover_reviewed_multicity(manifest(tmp_path),'Gamma','Alpha')
    assert not result.city_paths
    assert 'NO_DISCOVERED_PATH_IN_REVIEWED_COVERAGE' in result.warnings


def test_bounds(tmp_path):
    with pytest.raises(ValueError):
        discover_reviewed_multicity(manifest(tmp_path),'Alpha','Gamma',max_legs=5)
