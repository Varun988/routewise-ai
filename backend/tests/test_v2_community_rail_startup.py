from pathlib import Path
import pytest
from routewise.api.live_startup import _review_community_rail_dataset

def test_opt_in_disabled():
    assert _review_community_rail_dataset(None) is None
    assert _review_community_rail_dataset('') is None

def test_valid_absolute_json(tmp_path):
    path=tmp_path/'trains.json'
    path.write_text('[]')
    assert _review_community_rail_dataset(str(path))==str(path)

def test_missing_relative_and_non_json_rejected(tmp_path):
    with pytest.raises(ValueError):
        _review_community_rail_dataset('trains.json')
    with pytest.raises(ValueError):
        _review_community_rail_dataset(str(tmp_path/'missing.json'))
    other=tmp_path/'trains.txt'
    other.write_text('[]')
    with pytest.raises(ValueError):
        _review_community_rail_dataset(str(other))
