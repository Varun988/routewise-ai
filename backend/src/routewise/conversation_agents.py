import re
from datetime import date, timedelta
from uuid import uuid4

CITIES={'bangalore':'Bengaluru','bengaluru':'Bengaluru','delhi':'Delhi','hyderabad':'Hyderabad','mumbai':'Mumbai','ahmedabad':'Ahmedabad','chennai':'Chennai','pune':'Pune','kolkata':'Kolkata'}
MODES={'TRAIN','BUS','FLIGHT'}

def interpret(message, previous=None, today=None):
    if not isinstance(message,str) or not 0<len(message.strip())<=2000: raise ValueError('Invalid message')
    f=dict(previous or {}); s=message.lower(); today=today or date.today()
    names='|'.join(map(re.escape,sorted(CITIES,key=len,reverse=True)))
    match=re.search(r'\b('+names+r')\s+to\s+('+names+r')\b',s)
    if match: f.update(origin=CITIES[match.group(1)],destination=CITIES[match.group(2)])
    match=re.search(r'\b(20\d{2}-\d{2}-\d{2})\b',s)
    if match: f['departure_date']=match.group(1)
    elif 'tomorrow' in s: f['departure_date']=(today+timedelta(days=1)).isoformat()
    elif 'today' in s: f['departure_date']=today.isoformat()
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
    if not 0<=int(f['max_transfers'])<=5 or not 1<=int(f['max_results'])<=30: raise ValueError('Invalid limits')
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
    return text+' Availability and booking are not guaranteed. Local transfers may be unpriced. Global optimality is not guaranteed.'

class Sessions:
    def __init__(self): self.data={}
    def read(self,key): return dict(self.data.get(key,{}))
    def save(self,key,fields):
        key=key or uuid4().hex; self.data[key]=dict(fields); return key
