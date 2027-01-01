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


# ROUTEWISE_RAIL_DISCOVERY_VISIBILITY_2027
# Request-local discovery evidence, separate from routing inventory and failures.
# Never store raw provider objects, messages, credentials, or fare claims.
_discovery = ContextVar('routewise_rail_discovery', default=None)

def begin_discovery():
    return _discovery.set([])

def finish_discovery(token):
    records = tuple(_discovery.get() or ())
    _discovery.reset(token)
    return records

def record_comparison(comparison):
    import re
    current = _discovery.get()
    if current is None:
        return
    audit = comparison.candidate_audit
    selected = tuple(audit.selected) if audit is not None else ()
    observed = {}
    for row in comparison.observations[:10]:
        if len(row) >= 5 and isinstance(row[0], str) and re.fullmatch(r'[0-9]{5}',row[0]):
            observed[row[0]] = row
    rejected = {}
    allowed_reasons = {
        'fare freshness unverified', 'provider incomplete',
        'validation failed:SCHEDULE', 'validation failed:FARE',
        'validation failed:AVAILABILITY', 'validation failed:LEG_COMPOSITION',
        'validation failed', 'cancellation unverified or affecting',
    }
    for number, reason in comparison.rejected[:10]:
        if isinstance(number,str) and re.fullmatch(r'[0-9]{5}',number):
            rejected[number] = reason if reason in allowed_reasons else 'OTHER_REJECTION'
    numbers = tuple(dict.fromkeys((*selected,*observed,*rejected)))[:10]
    safe_categories = {'AVAILABLE','RAC','WAITLIST','WL','UNAVAILABLE','SOLD_OUT','CANCELLED','UNKNOWN'}
    for number in numbers:
        row = observed.get(number)
        category = row[2].upper() if row and isinstance(row[2],str) else 'UNKNOWN'
        if category not in safe_categories:
            category = 'UNKNOWN'
        status = row[1] if row and isinstance(row[1],str) else None
        if status is not None and not re.fullmatch(r'[A-Za-z0-9 /._-]{1,60}',status):
            status = None
        # Availability observation only, never a route guarantee.
        exclusion = None
        if row and not bool(row[3]) and not bool(row[4]):
            if category in ('WAITLIST', 'WL'):
                exclusion = 'WAITLIST'
            elif category == 'RAC':
                from .provider_adapters import effective_rail_rac
                if not effective_rail_rac(False):
                    exclusion = 'RAC_NOT_ALLOWED'
        current.append({
            'kind':'TRAIN', 'train_number':number,
            'availability_exclusion':exclusion,
            'availability_category':category,
            'availability_status':status,
            'availability_cached':bool(row[4]) if row else None,
            'availability_eligible':bool(row[3]) if row else False,
            'rejection_reason':rejected.get(number),
            'routing_guaranteed':False,
        })
    reasons = dict(audit.reasons) if audit is not None else {}
    safe_audit_keys = {'SELECTED','INVALID_TRAIN_NUMBER','ENDPOINT_MISMATCH',
                       'DUPLICATE','CANDIDATE_CAP','NON_OBJECT_ROW'}
    current.append({
        'kind':'SUMMARY', 'candidate_rows':audit.total_rows if audit is not None else None,
        'candidate_audit':{k:v for k,v in reasons.items() if k in safe_audit_keys},
        'selected_candidates':len(selected),
        'rejected_candidates':len(comparison.rejected),
        'rail_operations_executed':comparison.executed,
        'provider_incomplete':bool(comparison.incomplete),
        'routing_guaranteed':False,
    })
