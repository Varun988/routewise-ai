"""Offline guardrails for community-to-existing-rail-comparison integration."""
from datetime import date
import pytest
from routewise.providers.rail_compare import compare_rail

class NoCallPlanner:
    def execute(self,*args,**kwargs):
        raise AssertionError('No provider call expected')

def test_empty_explicit_candidates_never_search():
    result=compare_rail(NoCallPlanner(),'offline',origin='ADI',destination='NDLS',
                        travel_date=date(2027,1,5),candidate_numbers=())
    assert result.journeys==() and result.executed==0 and not result.incomplete

def test_invalid_explicit_candidates_rejected_before_network():
    for candidates in (('1234',),('12345','12345'),['12345']):
        with pytest.raises(ValueError):
            compare_rail(NoCallPlanner(),'offline',origin='ADI',destination='NDLS',
                         travel_date=date(2027,1,5),candidate_numbers=candidates)

def test_candidate_budget_rejected_before_network():
    with pytest.raises(ValueError):
        compare_rail(NoCallPlanner(),'offline',origin='ADI',destination='NDLS',
                     travel_date=date(2027,1,5),max_candidates=1,
                     candidate_numbers=('12345','23456'))
