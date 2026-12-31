"""Request-local, allowlisted railway failure diagnostics. No raw responses."""
from contextvars import ContextVar

_active = ContextVar('routewise_rail_lookup_trace', default=None)
_ALLOWED = frozenset({
    'HTTP_400','HTTP_401','HTTP_403','HTTP_404','HTTP_429','HTTP_5XX',
    'HTTP_OTHER','TIMEOUT','NETWORK','BAD_JSON','BAD_RESPONSE','TOO_LARGE',
    'DISABLED','NO_CREDENTIAL','budget exhausted','provider not configured',
    'invalid credit cost',
})
_OPERATIONS = {'search':'Search','schedule':'Schedule','fare':'Fare',
               'availability':'Availability'}

def start():
    return _active.set([])

def finish(token):
    entries = tuple(_active.get() or ())
    _active.reset(token)
    return entries

def capture(errors):
    current = _active.get()
    if current is None:
        return
    for lookup, raw in errors.items():
        query = getattr(lookup, 'query', None)
        operation = getattr(query, 'operation', None)
        if operation is None:
            operation = getattr(query, 'kind', None)
        if operation is None:
            operation = getattr(query, 'action', None)
        stage = _OPERATIONS.get(operation, 'Unknown') if isinstance(operation, str) else 'Unknown'
        reason = raw if isinstance(raw, str) and raw in _ALLOWED else 'OTHER'
        current.append((stage, reason))

def failure_type(entries, default):
    if not entries:
        return default
    stage, reason = entries[0]
    codes = {'budget exhausted':'BudgetExhausted',
             'provider not configured':'ProviderUnavailable',
             'invalid credit cost':'InvalidCreditCost'}
    label = codes.get(reason, reason.replace('_',''))
    # Restrict length and alphabet to safe, fixed labels.
    return 'RailLookup' + stage + label
