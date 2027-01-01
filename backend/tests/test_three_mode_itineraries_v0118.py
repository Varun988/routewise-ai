"""Provider-shaped SYNTHETIC records, never real fares or booking evidence.

Exercises actual v0.11.7 graph -> plan -> provider -> stop normalization ->
transfer feasibility -> preferences, with only the provider executor mocked.
"""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
import pytest
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import Stop, LocationRegistry
from routewise.located_multimodal_pipeline import search_located_network
from routewise.transfer_feasibility import LocalTransfer
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode
from routewise.journey_preferences import TravelPreferences
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.provider_coordinator import ExecutionReport, QueryOutcome

IST=timezone(timedelta(hours=5,minutes=30))
DAY=date(2027,1,2)


def when(hour, minute=0, day=2):
    return datetime(2027,1,day,hour,minute,tzinfo=IST)


def preview(mode, service, origin, destination, depart, arrive, fare,
            status='AVAILABLE'):
    return OptionPreview(mode,'fixture',service,origin,destination,depart,arrive,
                         fare,when(7),availability_status=status)


def inventory():
    return (
        preview(Mode.TRAIN,'T1','RA','RB',when(8),when(12),100000,'CONFIRMED'),
        preview(Mode.BUS,'B1','BB','BC',when(14),when(18),80000),
        preview(Mode.FLIGHT,'F1','FCA','FDA',when(22),when(23,30),150000),
        preview(Mode.FLIGHT,'DIRECT','FAA','FDA',when(9),when(11),600000),
    )


def registry(*, transfer_one=True, transfer_two=True):
    stops=[Stop('rail:A','A','TRAIN','RA','A railway'),
           Stop('rail:B','B','TRAIN','RB','B railway'),
           Stop('bus:B','B','BUS','BB','B bus terminal'),
           Stop('bus:C','C','BUS','BC','C bus terminal'),
           Stop('air:C','C','FLIGHT','FCA','C airport'),
           Stop('air:D','D','FLIGHT','FDA','D airport'),
           Stop('air:A','A','FLIGHT','FAA','A airport')]
    transfers=[]
    if transfer_one:
        transfers.append(LocalTransfer('rail:B','bus:B',30,10000))
    if transfer_two:
        transfers.append(LocalTransfer('bus:C','air:C',30,20000))
    return LocationRegistry('fixture-v1',stops,transfers=transfers)


def edges():
    return [NetworkEdge('A','D','FLIGHT',600000,120),
            NetworkEdge('A','B','TRAIN',100000,240),
            NetworkEdge('B','C','BUS',80000,240),
            NetworkEdge('C','D','FLIGHT',150000,90)]


def run(*, items=None, reg=None, prefs=None, failed=0):
    if items is None: items=inventory()
    if reg is None: reg=registry()
    captured=[]
    def execute(plan, guard, **kwargs):
        captured.extend(plan.queries)
        return ExecutionReport(tuple(items),tuple(QueryOutcome(q,'OK','fixture')
            for q in plan.queries),len(plan.queries),0,failed,False)
    with patch('routewise.located_multimodal_pipeline.execute_multimodal_plan',side_effect=execute):
        result=search_located_network(edges(),registry=reg,origin='A',
            destination='D',journey_date=DAY,
            guard=ProviderGuard({'kiwi':GuardPolicy()},enabled=False),
            preferences=prefs,
            rail_search=lambda **kwargs: (),
            bus_search=lambda **kwargs: (),
            flight_search=lambda **kwargs: ())
    return result,captured


def modes(route):
    return tuple(x.mode for x in route.legs)


def test_three_modes_cheapest_includes_two_local_transfers():
    result,queries=run()
    assert {q.mode for q in queries}=={'TRAIN','BUS','FLIGHT'}
    assert modes(result.routes[0])==(Mode.TRAIN,Mode.BUS,Mode.FLIGHT)
    assert result.routes[0].total_fare_paise==360000
    assert tuple(t.duration_minutes for t in result.routes[0].transfers)==(30,30)
    assert [(x.origin_stop,x.destination_stop) for x in result.routes[0].legs]==[
        ('rail:A','rail:B'),('bus:B','bus:C'),('air:C','air:D')]
    assert any(modes(r)==(Mode.FLIGHT,) for r in result.routes)


def test_fastest_prefers_direct_flight():
    result,_=run(prefs=TravelPreferences(priority='FASTEST'))
    assert modes(result.routes[0])==(Mode.FLIGHT,)
    assert result.routes[0].total_fare_paise==600000


@pytest.mark.parametrize('one,two',[(False,True),(True,False),(False,False)])
def test_missing_transfer_rejects_three_mode_route(one,two):
    result,_=run(reg=registry(transfer_one=one,transfer_two=two))
    assert not any(len(r.legs)==3 for r in result.routes)
    assert any(modes(r)==(Mode.FLIGHT,) for r in result.routes)


def test_insufficient_airport_connection_rejects_three_mode_route():
    items=list(inventory())
    items[2]=replace(items[2],departure=when(20),arrival=when(21,30))
    result,_=run(items=items)
    assert not any(len(r.legs)==3 for r in result.routes)


@pytest.mark.parametrize('status', ['WL','WAITLIST','CANCELLED'])
def test_unusable_train_rejected(status):
    items=list(inventory())
    items[0]=replace(items[0],availability_status=status)
    result,_=run(items=items)
    assert not any(len(r.legs)==3 for r in result.routes)


def test_rac_requires_explicit_opt_in():
    items=list(inventory())
    items[0]=replace(items[0],availability_status='RAC')
    default,_=run(items=items)
    allowed,_=run(items=items,prefs=TravelPreferences(allow_rac=True))
    assert not any(len(r.legs)==3 for r in default.routes)
    assert any(len(r.legs)==3 for r in allowed.routes)


def test_provider_failure_is_visible():
    result,_=run(failed=1)
    assert 'PROVIDER_FAILURE' in result.warnings
    assert not result.complete


def test_overnight_three_mode_connection():
    items=list(inventory())
    items[2]=replace(items[2],departure=when(1,day=3),arrival=when(3,day=3))
    result,_=run(items=items)
    assert any(len(r.legs)==3 for r in result.routes)


def test_transfer_fare_changes_cheapest_rank():
    reg=registry()
    transfers=(LocalTransfer('rail:B','bus:B',30,250000),
               LocalTransfer('bus:C','air:C',30,20000))
    reg=LocationRegistry('expensive-transfer',reg.stops,transfers=transfers)
    result,_=run(reg=reg)
    assert modes(result.routes[0])==(Mode.FLIGHT,)


@pytest.mark.parametrize('order', [
    ('TRAIN','BUS','FLIGHT'),('TRAIN','FLIGHT','BUS'),
    ('BUS','TRAIN','FLIGHT'),('BUS','FLIGHT','TRAIN'),
    ('FLIGHT','TRAIN','BUS'),('FLIGHT','BUS','TRAIN'),
])
def test_all_three_mode_permutations(order):
    cities=('A','B','C','D')
    stops=[]
    legs=[]
    for i,mode in enumerate(order):
        a,b=cities[i:i+2]
        code_a=f'{mode[0]}{chr(65+i)}{a}'
        code_b=f'{mode[0]}{chr(65+i)}{b}'
        stops.extend([Stop(f'{mode}:{i}:{a}',a,mode,code_a,f'{mode} {a}'),
                      Stop(f'{mode}:{i}:{b}',b,mode,code_b,f'{mode} {b}')])
        dep,arr=((8,10),(14,16),(21,23))[i]
        legs.append(preview(Mode(mode),f'S{i}',code_a,code_b,
                            when(dep),when(arr),100000))
    transfers=[LocalTransfer(stops[1].stop_id,stops[2].stop_id,30,10000),
               LocalTransfer(stops[3].stop_id,stops[4].stop_id,30,10000)]
    reg=LocationRegistry('permutation',stops,transfers=transfers)
    network=[NetworkEdge(cities[i],cities[i+1],mode,100000,120)
             for i,mode in enumerate(order)]
    def execute(plan,guard,**kw):
        return ExecutionReport(tuple(legs),tuple(QueryOutcome(q,'OK','fixture')
            for q in plan.queries),len(plan.queries),0,0,False)
    with patch('routewise.located_multimodal_pipeline.execute_multimodal_plan',side_effect=execute):
        result=search_located_network(network,registry=reg,origin='A',destination='D',
            journey_date=DAY,guard=ProviderGuard({'kiwi':GuardPolicy()},enabled=False))
    assert len(result.routes)==1
    assert tuple(m.value for m in modes(result.routes[0]))==order
    assert result.routes[0].total_fare_paise==320000

