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
