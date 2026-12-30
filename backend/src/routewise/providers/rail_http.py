import json,os,re
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from dataclasses import dataclass
from .base import ProviderError
from .rail_requests import requests_opener
class RailTransportError(ProviderError):
    CATEGORIES=frozenset({'HTTP_400','HTTP_401','HTTP_403','HTTP_404','HTTP_429','HTTP_5XX','HTTP_OTHER','TIMEOUT','NETWORK','BAD_JSON','BAD_RESPONSE','TOO_LARGE','DISABLED','NO_CREDENTIAL'})
    def __init__(self,category):
        self.category=category if category in self.CATEGORIES else 'HTTP_OTHER'
        super().__init__(self.category)

HOST='https://api.irctc.dev'
def station(x):
    if not isinstance(x,str) or not re.fullmatch('[A-Z0-9]{2,6}',x):raise ValueError('Invalid station code')
    return x
def train(x):
    if not isinstance(x,str) or not re.fullmatch('[0-9]{5}',x):raise ValueError('Invalid train number')
    return x
def day(x):
    if isinstance(x,date):return x
    return date.fromisoformat(x)
def token(x):
    if not isinstance(x,str) or not re.fullmatch('[A-Z0-9]{1,5}',x):raise ValueError('Invalid class/quota')
    return x
class RailHttpClient:
    def __init__(self,*,enabled=False,api_key=None,timeout_seconds=6,opener=None):
        if type(enabled) is not bool or not isinstance(timeout_seconds,(int,float)) or isinstance(timeout_seconds,bool) or not 0<timeout_seconds<=30:raise ValueError('Invalid settings')
        self.enabled=enabled;self.key=api_key if api_key is not None else os.getenv('ROUTEWISE_RAIL_API_KEY')
        self.timeout=timeout_seconds;self.opener=opener or requests_opener
    def _get(self,path,params):
        if not self.enabled:raise RailTransportError('DISABLED')
        if not isinstance(self.key,str) or not self.key:raise RailTransportError('NO_CREDENTIAL')
        req=Request(HOST+path+('?' + urlencode(params) if params else ''),headers={'x-api-key':self.key,'accept':'application/json'},method='GET')
        try:
            with self.opener(req,timeout=self.timeout) as response:
                if getattr(response,'status',200)!=200:raise RailTransportError('HTTP_OTHER')
                raw=response.read(1048577)
        except HTTPError as exc:
            code=exc.code
            category='HTTP_'+str(code) if code in (400,401,403,404,429) else ('HTTP_5XX' if 500<=code<=599 else 'HTTP_OTHER')
            raise RailTransportError(category) from None
        except TimeoutError:
            raise RailTransportError('TIMEOUT') from None
        except URLError as exc:
            raise RailTransportError('TIMEOUT' if isinstance(exc.reason,TimeoutError) else 'NETWORK') from None
        except OSError:
            raise RailTransportError('NETWORK') from None
        if len(raw)>1048576:raise RailTransportError('TOO_LARGE')
        try:payload=json.loads(raw)
        except (ValueError,UnicodeError,TypeError):raise RailTransportError('BAD_JSON') from None
        if not isinstance(payload,(dict,list)) or isinstance(payload,dict) and payload.get('success') is False:raise RailTransportError('BAD_RESPONSE')
        return payload
    def cancellation(self):
        return self._get('/api/v1/trains/cancelled',{})
    def search(self,origin,destination,travel_date):
        return self._get('/api/v1/trains/search',{'from':station(origin),'to':station(destination),'date':day(travel_date).isoformat()})
    def schedule(self,number):return self._get('/api/v1/trains/'+train(number),{})
    def fare(self,number,origin,destination,travel_class,quota='GN'):
        return self._get('/api/v1/trains/'+train(number)+'/fare',{'from':station(origin),'to':station(destination),'class':token(travel_class),'quota':token(quota)})
    def availability(self,number,origin,destination,travel_date,travel_class,quota='GN'):
        return self._get('/api/v1/trains/'+train(number)+'/availability',{'from':station(origin),'to':station(destination),'date':day(travel_date).strftime('%d-%m-%Y'),'class':token(travel_class),'quota':token(quota)})
@dataclass(frozen=True)
class RailOperation:
    kind:str
    args:tuple
class RailOperationProvider:
    def __init__(self,client):self.client=client
    def quote(self,op):
        if not isinstance(op,RailOperation) or op.kind not in ('search','schedule','fare','availability','cancellation'):raise ProviderError('Invalid rail operation')
        return getattr(self.client,op.kind)(*op.args)
