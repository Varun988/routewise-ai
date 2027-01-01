from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
import pytest
from routewise.location_registry import Stop, LocationRegistry, LocationResolutionError
from routewise.located_multimodal_pipeline import search_located_network
from routewise.graph_discovery import NetworkEdge
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.provider_coordinator import ExecutionReport, QueryOutcome


def registry(ambiguous=False):
    stops = [Stop('air:DEL','Delhi','FLIGHT','DEL','Delhi airport'),
             Stop('air:BOM','Mumbai','FLIGHT','BOM','Mumbai airport')]
    if ambiguous:
        stops += [Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi station'),
                  Stop('rail:DLI','Delhi','TRAIN','DLI','Old Delhi station'),
                  Stop('rail:BCT','Mumbai','TRAIN','BCT','Mumbai station')]
    return LocationRegistry('v1',stops)


def edges(mode='FLIGHT'):
    return [NetworkEdge('Delhi','Mumbai',mode,300000,120)]


def guard():
    return ProviderGuard({'kiwi':GuardPolicy()},enabled=False)


def preview():
    now=datetime(2027,1,2,10,tzinfo=timezone(timedelta(hours=5,minutes=30)))
    return OptionPreview(Mode.FLIGHT,'kiwi','F1','DEL','BOM',now,
                         now+timedelta(hours=2),300000,now)


def execution(plan, inventory):
    return ExecutionReport(tuple(inventory),
        tuple(QueryOutcome(q,'OK','kiwi') for q in plan.queries),
        len(plan.queries),0,0,False)


def test_city_level_flight_end_to_end():
    captured=[]
    def fake(plan, guard, **kwargs):
        captured.extend(plan.queries)
        return execution(plan,[preview()])
    with patch('routewise.located_multimodal_pipeline.execute_multimodal_plan',side_effect=fake):
        result=search_located_network(edges(),registry=registry(),origin='Delhi',
            destination='Mumbai',journey_date=date(2027,1,2),guard=guard())
    assert (captured[0].origin,captured[0].destination)==('DEL','BOM')
    assert len(result.routes)==1
    assert result.routes[0].legs[0].origin_stop=='air:DEL'
    assert result.routes[0].total_fare_paise==300000
    assert 'CITY_ACCESS_EGRESS_NOT_PRICED' in result.warnings
    assert not result.booking_guaranteed


def test_ambiguous_rail_fails_before_provider_call(monkeypatch):
    monkeypatch.setenv("ROUTEWISE_MULTI_TERMINAL_ENABLED", "false")
    with patch('routewise.located_multimodal_pipeline.execute_multimodal_plan') as run:
        with pytest.raises(LocationResolutionError,match='Ambiguous'):
            search_located_network(edges('TRAIN'),registry=registry(True),
                origin='Delhi',destination='Mumbai',journey_date=date(2027,1,2),guard=guard())
        run.assert_not_called()


def test_unrecognized_inventory_stop_fails_closed():
    from dataclasses import replace
    def fake(plan, guard, **kwargs):
        return execution(plan,[replace(preview(),origin_stop='XXX')])
    with patch('routewise.located_multimodal_pipeline.execute_multimodal_plan',side_effect=fake):
        with pytest.raises(LocationResolutionError):
            search_located_network(edges(),registry=registry(),origin='Delhi',
                destination='Mumbai',journey_date=date(2027,1,2),guard=guard())


def test_missing_inventory_does_not_invent_route():
    with patch('routewise.located_multimodal_pipeline.execute_multimodal_plan',
               side_effect=lambda plan,guard,**kw:execution(plan,[])):
        result=search_located_network(edges(),registry=registry(),origin='Delhi',
            destination='Mumbai',journey_date=date(2027,1,2),guard=guard())
    assert result.routes==()
