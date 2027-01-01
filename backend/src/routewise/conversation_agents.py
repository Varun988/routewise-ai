import re
from datetime import date, timedelta
from uuid import uuid4

CITIES={'bangalore':'Bengaluru','bengaluru':'Bengaluru','delhi':'Delhi','hyderabad':'Hyderabad','mumbai':'Mumbai','ahmedabad':'Ahmedabad','chennai':'Chennai','pune':'Pune','kolkata':'Kolkata'}
MODES={'TRAIN','BUS','FLIGHT'}

_MONTHS = {'jan':1,'feb':2,'mar':3,'apr':4,'may':5,'jun':6,'jul':7,'aug':8,'sep':9,'oct':10,'nov':11,'dec':12}
_MONTH_PATTERN = r'january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec'

def _parse_natural_date(message):
    """Accept explicit day-month-year or month-day-year, without guessing year."""
    day_first = re.search(
        rf'(?<!\w)(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<month>{_MONTH_PATTERN})\.?\s*,?\s*(?P<year>20\d{{2}})(?!\d)',
        message, re.IGNORECASE)
    month_first = None if day_first else re.search(
        rf'(?<!\w)(?P<month>{_MONTH_PATTERN})\.?\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s*(?P<year>20\d{{2}})(?!\d)',
        message, re.IGNORECASE)
    match = day_first or month_first
    if not match:
        return None
    token = match.group('month').lower().rstrip('.')
    month = 9 if token == 'sept' else _MONTHS[token[:3]]
    try:
        return date(int(match.group('year')), month, int(match.group('day'))).isoformat()
    except ValueError as exc:
        raise ValueError('Invalid date') from exc

def interpret(message, previous=None, today=None):
    if not isinstance(message,str) or not 0<len(message.strip())<=2000: raise ValueError('Invalid message')
    f=dict(previous or {}); s=message.lower(); today=today or date.today()
    names='|'.join(map(re.escape,sorted(CITIES,key=len,reverse=True)))
    match=re.search(r'\b('+names+r')\s+to\s+('+names+r')\b',s)
    if match: f.update(origin=CITIES[match.group(1)],destination=CITIES[match.group(2)])
    match=re.search(r'\b(20\d{2}-\d{2}-\d{2})\b',s)
    if match: f['departure_date']=match.group(1)
    elif (natural_date := _parse_natural_date(s)) is not None:
        f['departure_date']=natural_date
    elif 'tomorrow' in s: f['departure_date']=(today+timedelta(days=1)).isoformat()
    elif 'today' in s: f['departure_date']=today.isoformat()
    # Budget refinement and explicit removal.
    if re.search(r'\b(?:forget|remove|clear|drop)\s+(?:the\s+|my\s+)?budget\b', s):
        f.pop('max_fare_paise', None)
    else:
        budget=re.search(r'\b(?:under|below|within|budget(?:\s+of)?)\s*(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*)\b',s)
        if budget and not re.match(r'\s*hours?\b',s[budget.end():]):
            f['max_fare_paise']=int(budget.group(1).replace(',',''))*100
    patterns={'TRAIN':r'trains?|rail','BUS':r'buses|bus','FLIGHT':r'flights?|planes?'}
    mentioned={m for m,p in patterns.items() if re.search(r'\b(?:'+p+r')\b',s)}
    excluded={m for m,p in patterns.items() if re.search(r'\b(?:no|avoid|without|exclude)\s+(?:the\s+)?(?:'+p+r')\b',s)}
    if re.search(r'\b(?:only|just)\s+(?:by\s+)?(?:trains?|rail|buses|bus|flights?|planes?)',s):
        f['allowed_modes']=[m for m in ('TRAIN','BUS','FLIGHT') if m in mentioned and m not in excluded]
    elif excluded:
        f['allowed_modes']=[m for m in f.get('allowed_modes',['TRAIN','BUS','FLIGHT']) if m not in excluded]
    if re.search(r'\b(?:all modes|any mode)\b',s): f['allowed_modes']=['TRAIN','BUS','FLIGHT']
    if 'cheapest' in s: f['priority']='CHEAPEST' 
    if 'fastest' in s: f['priority']='FASTEST'
    match=re.search(r'\b(?:under|within)\s+(\d+)\s+hours?\b',s)
    if match: f['max_duration_minutes']=int(match.group(1))*60
    if 'no waitlist' in s or 'no waitlisted' in s or 'confirmed only' in s: f['allow_unknown_availability']=False
    if 'no rac' in s: f['allow_rac']=False
    if 'allow rac' in s: f['allow_rac']=True
    f.setdefault('priority','CHEAPEST'); f.setdefault('allowed_modes',['TRAIN','BUS','FLIGHT'])
    f.setdefault('allow_rac',False); f.setdefault('allow_unknown_availability',True)
    f.setdefault('max_transfers',2); f.setdefault('max_results',10)
    if f['priority'] not in ('CHEAPEST','FASTEST'): raise ValueError('Invalid priority')
    if not f['allowed_modes'] or not set(f['allowed_modes']).issubset(MODES): raise ValueError('Invalid modes')
    if not 0<=int(f['max_transfers'])<=3 or not 1<=int(f['max_results'])<=10: raise ValueError('Invalid limits')
    if f.get('departure_date'):
        try: date.fromisoformat(f['departure_date'])
        except (ValueError,TypeError): raise ValueError('Invalid date')
    if f.get('origin') and f.get('origin')==f.get('destination'): raise ValueError('Same origin and destination')
    missing=[k for k in ('origin','destination','departure_date') if not f.get(k)]
    return f,missing

# ROUTEWISE_AGENT_EVIDENCE_EXPLANATION_PHASE_A
def explain(result):
    """Explain only structured V2 evidence. No inferred services or guarantees."""
    if not isinstance(result, dict):
        return 'Search results could not be interpreted safely.'
    routes = result.get('routes') if isinstance(result.get('routes'), list) else []
    conditional = result.get('conditional_routes') if isinstance(result.get('conditional_routes'), list) else []
    text = f'{len(routes)} standard route(s) and {len(conditional)} conditional self-managed route(s).'
    coverage = result.get('search_coverage')
    if isinstance(coverage, dict):
        cached = coverage.get('cached_provider_queries')
        if type(cached) is int and cached > 0:
            text += f' {cached} provider query result(s) reused from cache; fares and availability remain unverified.'
    if routes and isinstance(routes[0], dict):
        first = routes[0]
        fare = first.get('total_fare_paise')
        if type(fare) is int and fare >= 0:
            text += f' First listed fare: INR {fare / 100:,.2f}.'
        duration = first.get('duration_minutes')
        if type(duration) is int and duration >= 0:
            text += f' First listed duration: {duration // 60}h {duration % 60}m.'
        legs = first.get('legs')
        if isinstance(legs, list):
            modes = [leg['mode'] for leg in legs if isinstance(leg, dict) and leg.get('mode') in MODES]
            if modes:
                text += ' First listed modes: ' + ' -> '.join(modes) + '.'
            for leg in legs[:3]:
                if not isinstance(leg, dict) or leg.get('mode') not in MODES:
                    continue
                origin, destination = leg.get('origin_stop'), leg.get('destination_stop')
                service = leg.get('service_id')
                if all(isinstance(x, str) and 0 < len(x) <= 100 for x in (origin, destination, service)):
                    text += f" {leg['mode']} {service}: {origin} to {destination}."
        transfers = first.get('local_transfers')
        if isinstance(transfers, list):
            count = sum(isinstance(x, dict) for x in transfers)
            if count:
                text += f' First listed journey includes {count} documented local transfer(s).'
        if len(routes) > 1 and isinstance(routes[1], dict):
            second = routes[1]
            fare2 = second.get('total_fare_paise')
            if type(fare2) is int and fare2 >= 0:
                text += f' Second listed fare: INR {fare2 / 100:,.2f}.'
                if type(fare) is int and fare >= 0:
                    diff = abs(fare2 - fare) / 100
                    if fare2 > fare:
                        text += f' Second listed route costs INR {diff:,.2f} more.'
                    elif fare2 < fare:
                        text += f' Second listed route costs INR {diff:,.2f} less.'
            duration2 = second.get('duration_minutes')
            if type(duration) is int and duration >= 0 and type(duration2) is int and duration2 >= 0 and duration != duration2:
                text += f' Duration difference between first two listed routes: {abs(duration2-duration)} minutes.'
    discovery = result.get('rail_discovery')
    if isinstance(discovery, list):
        observations = [r for r in discovery if isinstance(r, dict) and r.get('kind') == 'TRAIN']
        for record in observations[:5]:
            number = record.get('train_number')
            category = record.get('availability_category')
            status = record.get('availability_status')
            exclusion = record.get('availability_exclusion')
            if not isinstance(number, str) or not re.fullmatch(r'[0-9]{5}', number):
                continue
            if category not in ('AVAILABLE', 'RAC', 'WAITLIST', 'WL', 'UNAVAILABLE', 'SOLD_OUT', 'UNKNOWN', 'CANCELLED'):
                category = 'UNKNOWN'
            text += f' Discovered train {number}: {category}.'
            if isinstance(status, str) and re.fullmatch(r'[A-Za-z0-9 /._-]{1,60}', status):
                text += f' Provider-reported status: {status}.'
            if exclusion == 'WAITLIST':
                text += ' Excluded from recommended routes because it is waitlisted.'
            elif exclusion == 'RAC_NOT_ALLOWED':
                text += ' Excluded because RAC was not permitted.'
            elif record.get('availability_eligible') is False:
                text += ' This observation does not establish an eligible journey.'
            if record.get('availability_cached') is True:
                text += ' Availability observation was cached.'
        if len(observations) > 5:
            text += f' {len(observations) - 5} additional railway observation(s) are available in the structured results.'
    provider = result.get('provider_coverage')
    counts = provider.get('outcome_counts') if isinstance(provider, dict) else None
    if isinstance(counts, dict):
        excluded = counts.get('NO_ELIGIBLE_INVENTORY')
        if type(excluded) is int and excluded > 0:
            text += f' {excluded} provider query result(s) had no eligible inventory; this is not a provider transport failure.'
        failed = counts.get('FAILED')
        if type(failed) is int and failed > 0:
            text += f' {failed} provider query result(s) failed; coverage may be incomplete.'
    warnings = result.get('warnings')
    if isinstance(warnings, list) and warnings:
        if 'PROVIDER_QUERY_BUDGET_SKIPPED' in warnings or 'QUERY_PLAN_TRUNCATED' in warnings:
            text += ' Some searches were omitted due to configured query limits.'
        if 'NO_FEASIBLE_ROUTES' in warnings:
            text += ' No feasible recommended route was returned within the executed search coverage.'
        if 'CITY_ACCESS_EGRESS_NOT_PRICED' in warnings:
            text += ' City access and egress costs are not priced.'
        if 'PROVIDER_QUERY_FAILED' in warnings or 'PROVIDER_FAILURE' in warnings:
            text += ' Some provider results failed validation or execution.'
        text += ' Search warnings require review.'
    if conditional:
        text += ' Conditional connections are self-managed and not guaranteed.'
    return text + ' Availability and booking are not guaranteed. Local transfers may be unpriced. Global optimality is not guaranteed.'

class Sessions:
    def __init__(self): self.data={}
    def exists(self,key): return key in self.data
    def read(self,key): return dict(self.data.get(key,{}))
    def save(self,key,fields):
        key=key or uuid4().hex; self.data[key]=dict(fields); return key


# ROUTEWISE_EVIDENCE_B2
def evidence_question(message):
    """Narrow, deterministic result-question detection; never treat refinements as questions."""
    if not isinstance(message,str):return None
    s=message.strip().lower()
    # ROUTEWISE_AGENT_C4_FIX: common natural wording; evidence-only, never a search.
    match=re.fullmatch(r'why (?:did you|was|is) (?:leave out|exclude|reject) (?:the )?(?:train )?([0-9]{5})\??',s)
    if match:return ('train',match.group(1))
    if re.fullmatch(r'(?:why (?:was|is) )?(?:train )?([0-9]{5}) (?:excluded|rejected|waitlisted)\??',s):
        return ('train',re.search(r'[0-9]{5}',s).group())
    if re.fullmatch(r'why (?:was|is) train ([0-9]{5}) (?:excluded|rejected)\??',s):
        return ('train',re.search(r'[0-9]{5}',s).group())
    if re.fullmatch(r'(?:which|what) (?:was|is) (?:the )?cheapest (?:option|route|journey)\??',s):
        return ('cheapest',None)
    if re.fullmatch(r'(?:what|which) (?:was|is) (?:the )?(?:first|cheapest) (?:route|journey|option) fare\??',s):
        return ('cheapest',None)
    if re.fullmatch(r'(?:were|was) (?:any )?providers? (?:unavailable|failed)\??',s):
        return ('providers',None)
    # ROUTEWISE_AGENT_C2: additional bounded evidence questions.
    if re.fullmatch(r'(?:which|what) (?:was|is) (?:the )?fastest (?:route|journey|option)\??',s):
        return ('fastest',None)
    if re.fullmatch(r'(?:how much (?:more|less) expensive (?:was|is) (?:the )?second (?:route|journey|option)|what (?:was|is) (?:the )?fare difference between (?:the )?first (?:and|&) second (?:routes|journeys|options))\??',s):
        return ('fare_difference',None)
    if re.fullmatch(r'(?:which|what) (?:transport )?modes? (?:were|was|are|is) used(?: in (?:the )?first (?:route|journey|option))?\??',s):
        return ('modes',None)
    if re.fullmatch(r'(?:what (?:information|data) (?:was|is) missing|(?:were|was) (?:any )?searches? (?:skipped|incomplete)|why (?:was|is) (?:the )?search incomplete)\??',s):
        return ('coverage',None)
    return None

def explain_evidence_question(message,evidence):
    query=evidence_question(message)
    if query is None:return None
    if not isinstance(evidence,dict):
        return 'Previous search evidence is unavailable or expired. Run a new search to answer this question.'
    kind,number=query
    if kind=='train':
        records=evidence.get('rail_discovery') or []
        match=next((r for r in records if isinstance(r,dict) and r.get('train_number')==number),None)
        if match is None:return f'Train {number} is not present in the stored search observations; its exclusion cannot be determined.'
        reason=match.get('availability_exclusion')
        if reason=='WAITLIST':return f'Train {number} was excluded because the recorded availability was waitlisted. Availability is not guaranteed.'
        if reason=='RAC_NOT_ALLOWED':return f'Train {number} was excluded because RAC was not allowed for that search. Availability is not guaranteed.'
        return f'Train {number} was observed, but the stored evidence does not establish a specific availability exclusion reason.'
    if kind=='cheapest':
        routes=evidence.get('routes') or []
        priced=[(r['total_fare_paise'],i+1) for i,r in enumerate(routes)
                if isinstance(r,dict) and type(r.get('total_fare_paise')) is int and r['total_fare_paise']>=0]
        if not priced:return 'No priced recommended route is available in the stored search evidence.'
        fare,index=min(priced)
        return f'Among the stored recommended routes, route {index} has the lowest listed fare: INR {fare/100:,.2f}. Global optimality and booking are not guaranteed.'
    # ROUTEWISE_AGENT_C2: use only stored V2 route facts.
    routes=evidence.get('routes') if isinstance(evidence.get('routes'),list) else []
    if kind=='fastest':
        timed=[(r['duration_minutes'],i+1) for i,r in enumerate(routes)
               if isinstance(r,dict) and type(r.get('duration_minutes')) is int and r['duration_minutes']>=0]
        if not timed:return 'No journey duration is available in the stored recommended routes.'
        duration,index=min(timed)
        return f'Among the stored recommended routes, route {index} has the shortest listed duration: {duration//60}h {duration%60}m. This does not establish a globally fastest journey.'
    if kind=='fare_difference':
        if len(routes)<2 or not all(isinstance(x,dict) and type(x.get('total_fare_paise')) is int and x['total_fare_paise']>=0 for x in routes[:2]):
            return 'The stored evidence does not contain two priced recommended routes to compare.'
        delta=routes[1]['total_fare_paise']-routes[0]['total_fare_paise']
        if delta==0:return 'The first two stored recommended routes have equal listed fares.'
        direction='more' if delta>0 else 'less'
        return f'The second stored recommended route costs INR {abs(delta)/100:,.2f} {direction} than the first. Fares are not guaranteed.'
    if kind=='modes':
        if not routes or not isinstance(routes[0],dict):
            return 'No recommended journey legs are available in the stored evidence.'
        legs=routes[0].get('legs')
        if not isinstance(legs,list):return 'The stored first route has no leg information.'
        modes=[x['mode'] for x in legs if isinstance(x,dict) and x.get('mode') in MODES]
        if not modes:return 'No supported transport modes are documented for the first stored route.'
        return 'The first stored recommended route uses: '+' -> '.join(modes)+'.'
    if kind=='coverage':
        coverage=evidence.get('search_coverage') if isinstance(evidence.get('search_coverage'),dict) else {}
        warnings=evidence.get('warnings') if isinstance(evidence.get('warnings'),list) else []
        pieces=[]
        for key,label in [('planned_queries','planned'),('attempted_queries','attempted'),('skipped_queries','skipped'),('failed_queries','failed')]:
            value=coverage.get(key)
            if type(value) is int and value>=0:pieces.append(f'{value} {label} provider queries')
        if pieces:
            answer='Stored search coverage: '+', '.join(pieces)+'.'
        else:
            answer='The stored evidence does not contain query coverage counts.'
        if warnings:answer+=' Search warnings were reported; see the structured results for their codes.'
        return answer+' Missing provider results do not establish that no services exist.'
    counts=(evidence.get('provider_coverage') or {}).get('outcome_counts') or {}
    failed=counts.get('FAILED')
    if type(failed) is int:return f'The stored search reported {failed} failed provider query result(s). This does not establish that no tickets exist.'
    return 'The stored evidence does not include a provider failure count.'


# ROUTEWISE_AGENT_C1
from pydantic import BaseModel as _C1BaseModel, ConfigDict as _C1ConfigDict
from typing import Literal as _C1Literal
class MessageClassification(_C1BaseModel):
    model_config=_C1ConfigDict(extra='forbid',strict=True)
    message_type:_C1Literal['NEW_SEARCH','REFINE_SEARCH','EVIDENCE_QUESTION','CLARIFICATION','UNKNOWN']
    subject:_C1Literal['TRAIN','ROUTE','PROVIDER','NONE']='NONE'
    reference_id:str|None=None
    confidence:_C1Literal['HIGH','LOW']='LOW'

def deterministic_classification(message, previous=None):
    found=evidence_question(message)
    if found:
        kind,ref=found
        return MessageClassification(message_type='EVIDENCE_QUESTION',
            subject={'train':'TRAIN','cheapest':'ROUTE','fastest':'ROUTE','fare_difference':'ROUTE','modes':'ROUTE','coverage':'PROVIDER','providers':'PROVIDER'}[kind],
            reference_id=ref,confidence='HIGH')
    # Preserve existing deterministic interpretation for unrecognized messages.
    return MessageClassification(message_type='REFINE_SEARCH' if previous else 'NEW_SEARCH')

def evidence_message_for_classification(message, classification):
    if evidence_question(message):return message
    if classification.message_type!='EVIDENCE_QUESTION':return message
    if classification.subject=='TRAIN' and classification.reference_id and re.fullmatch(r'[0-9]{5}',classification.reference_id):
        return 'why was train '+classification.reference_id+' excluded?'
    return None
