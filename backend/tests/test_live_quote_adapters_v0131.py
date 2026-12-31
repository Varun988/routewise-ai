from datetime import date
import pytest
from routewise.live_quote_adapters import make_curated_bus_lookup, make_planned_rail_search


def test_empty_bus_selection_does_not_call_provider():
    def fail(*args,**kwargs):
        raise AssertionError('Unexpected provider call')
    lookup=make_curated_bus_lookup({},quote_call=fail)
    assert lookup(origin='Delhi',destination='Jaipur',journey_date=date(2027,1,20))==()


def test_bus_quote_budget_rejects_before_provider_call():
    called=[]
    def fake(*args,**kwargs):
        called.append(1)
    key=('delhi','jaipur','2027-01-20')
    selection=('ref','3','ISBT','Sindhi Camp')
    lookup=make_curated_bus_lookup({key:[selection,selection,selection]},
                                   quote_call=fake,max_quotes=2)
    with pytest.raises(ValueError,match='budget'):
        lookup(origin='Delhi',destination='Jaipur',journey_date=date(2027,1,20))
    assert not called


def test_rail_requires_planner():
    with pytest.raises(ValueError,match='RequestPlanner'):
        make_planned_rail_search(None)


def test_rail_budget_validation():
    class Planner:
        def execute(self,*args,**kwargs):
            raise AssertionError('Unexpected provider call')
    with pytest.raises(ValueError,match='budget'):
        make_planned_rail_search(Planner(),max_candidates=4)
