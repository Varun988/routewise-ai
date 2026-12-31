"""Offline tests for rail search candidate screening."""
from routewise.providers.rail_candidate_audit import audit_search_candidates
import pytest

def test_valid_and_mismatched_rows():
    rows=[{'trainNo':'12345','fromStation':'BCT','toStation':'NDLS'},
          {'trainNo':'23456','fromStation':'ADI','toStation':'NDLS'},
          {'trainNo':23456,'fromStation':'ADI','toStation':'NDLS'},
          {'trainNo':'23456','fromStation':'ADI','toStation':'NDLS'}]
    result=audit_search_candidates(rows,origin='ADI',destination='NDLS')
    assert result.selected==('23456',)
    assert dict(result.reasons)=={'DUPLICATE':1,'ENDPOINT_MISMATCH':1,'INVALID_TRAIN_NUMBER':1,'SELECTED':1}

def test_cap_and_non_object():
    rows=[None]+[{'trainNo':str(10000+i),'fromStation':'ADI','toStation':'NDLS'} for i in range(4)]
    result=audit_search_candidates(rows,origin='ADI',destination='NDLS',max_candidates=2)
    assert len(result.selected)==2
    assert dict(result.reasons)['CANDIDATE_CAP']==2
    assert dict(result.reasons)['NON_OBJECT_ROW']==1

def test_empty_and_invalid_cap():
    assert audit_search_candidates([],origin='ADI',destination='NDLS').selected==()
    with pytest.raises(ValueError):
        audit_search_candidates([],origin='ADI',destination='NDLS',max_candidates=0)
