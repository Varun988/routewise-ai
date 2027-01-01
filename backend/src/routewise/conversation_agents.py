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

def explain(result):
    routes=result.get('routes') or []; conditional=result.get('conditional_routes') or []
    text=f'{len(routes)} standard route(s) and {len(conditional)} conditional self-managed route(s).'
    if routes and type(routes[0].get('total_fare_paise')) is int:
        text+=f" First listed fare: INR {routes[0]['total_fare_paise']/100:,.2f}."
    coverage = result.get('search_coverage')
    if isinstance(coverage, dict):
        cached = coverage.get('cached_provider_queries')
        if type(cached) is int and cached > 0:
            text += f' {cached} provider query result(s) reused from cache; fares and availability remain unverified.'
    if routes and isinstance(routes[0],dict):
        duration=routes[0].get('total_duration_minutes')
        if type(duration) is int and duration>=0:
            text+=f' First listed duration: {duration//60}h {duration%60}m.'
        legs=routes[0].get('legs')
        if isinstance(legs,list):
            modes=[leg['mode'] for leg in legs if isinstance(leg,dict) and leg.get('mode') in MODES]
            if modes: text+=' First listed modes: '+' -> '.join(modes)+'.'
        if len(routes)>1 and isinstance(routes[1],dict):
            fare=routes[1].get('total_fare_paise')
            if type(fare) is int and fare>=0: text+=f' Second listed fare: INR {fare/100:,.2f}.'
    if result.get('warnings'): text+=' Search warnings require review.'
    if routes and isinstance(routes[0], dict):
        first = routes[0]
        transfers = first.get('local_transfers')
        if isinstance(transfers, list) and transfers:
            count = sum(bool(x) for x in transfers)
            if count:
                text += f' First listed journey includes {count} documented local transfer(s).'
        if len(routes) > 1 and isinstance(routes[1], dict):
            fare_a = first.get('total_fare_paise')
            fare_b = routes[1].get('total_fare_paise')
            if type(fare_a) is int and fare_a >= 0 and type(fare_b) is int and fare_b >= 0:
                diff = abs(fare_b-fare_a)/100
                if fare_b > fare_a:
                    text += f' Second listed route costs INR {diff:,.2f} more.'
                elif fare_b < fare_a:
                    text += f' Second listed route costs INR {diff:,.2f} less.'
            duration_a = first.get('total_duration_minutes')
            duration_b = routes[1].get('total_duration_minutes')
            if (type(duration_a) is int and duration_a >= 0 and
                    type(duration_b) is int and duration_b >= 0 and duration_a != duration_b):
                text += f' Duration difference between first two listed routes: {abs(duration_a-duration_b)} minutes.'
    return text+' Availability and booking are not guaranteed. Local transfers may be unpriced. Global optimality is not guaranteed.'   

class Sessions:
    def __init__(self): self.data={}
    def exists(self,key): return key in self.data
    def read(self,key): return dict(self.data.get(key,{}))
    def save(self,key,fields):
        key=key or uuid4().hex; self.data[key]=dict(fields); return key
