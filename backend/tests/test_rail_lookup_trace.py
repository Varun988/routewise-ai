from routewise.rail_lookup_trace import start, finish, capture, failure_type
from types import SimpleNamespace

def lookup(stage):
    class FakeLookup:
        def __init__(self, operation):
            self.query = SimpleNamespace(operation=operation)
    return FakeLookup(stage)

def test_sanitizes_secrets_and_unknown_categories():
    token=start()
    capture({lookup('fare'): 'token=supersecret'})
    got=finish(token)
    assert got == (('Fare','OTHER'),)
    assert 'supersecret' not in str(got)

def test_known_error_and_operation():
    token=start()
    capture({lookup('availability'): 'HTTP_429'})
    got=finish(token)
    assert failure_type(got,'RailLookupIncomplete') == 'RailLookupAvailabilityHTTP429'

def test_budget_and_no_cross_request_leakage():
    token=start()
    capture({lookup('schedule'): 'budget exhausted'})
    got=finish(token)
    assert failure_type(got,'x') == 'RailLookupScheduleBudgetExhausted'
    assert failure_type((), 'RailLookupIncomplete') == 'RailLookupIncomplete'

def test_no_capture_without_context():
    capture({lookup('fare'): 'HTTP_401'})
    assert failure_type((), 'RailLookupIncomplete') == 'RailLookupIncomplete'


# ROUTEWISE_RAIL_DISCOVERY_VISIBILITY_2027

def test_discovery_keeps_waitlist_outside_routing_inventory():
    from routewise.rail_lookup_trace import begin_discovery, finish_discovery, record_comparison
    audit=SimpleNamespace(selected=('12345',),reasons=(('SELECTED',1),),total_rows=1)
    comparison=SimpleNamespace(candidate_audit=audit,
        observations=(('12345','GNWL/25','WAITLIST',False,False,1200,False),),
        rejected=(('12345','validation failed:LEG_COMPOSITION'),),
        incomplete=False,executed=4)
    token=begin_discovery()
    record_comparison(comparison)
    records=finish_discovery(token)
    assert records[0]['train_number']=='12345'
    assert records[0]['availability_category']=='WAITLIST'
    assert records[0]['availability_eligible'] is False
    assert records[0]['routing_guaranteed'] is False
    assert records[-1]['kind']=='SUMMARY'
    assert records[-1]['rail_operations_executed']==4


def test_discovery_redacts_untrusted_status_and_resets():
    from routewise.rail_lookup_trace import begin_discovery, finish_discovery, record_comparison
    audit=SimpleNamespace(selected=('12345',),reasons=(),total_rows=1)
    comparison=SimpleNamespace(candidate_audit=audit,
        observations=(('12345','token=supersecret','UNKNOWN',False,False,0,False),),
        rejected=(),incomplete=False,executed=1)
    token=begin_discovery()
    record_comparison(comparison)
    records=finish_discovery(token)
    assert records[0]['availability_status'] is None
    assert 'supersecret' not in str(records)
    token=begin_discovery()
    assert finish_discovery(token)==()
