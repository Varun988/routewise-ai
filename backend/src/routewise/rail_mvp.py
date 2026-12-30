"""Bounded direct railway search. Live disabled unless explicitly configured.
Results are checked provider quotes, not booking guarantees.
"""
from datetime import date
import os
from uuid import uuid4
from .providers.rail_compare import compare_rail
from .providers.rail_http import RailHttpClient,RailOperationProvider,station,token
from .providers.request_planner import RequestPlanner
from .providers.persistent_budget import PersistentCreditLedger

class RailLiveDisabled(RuntimeError):pass

def _planner():
    if os.getenv('ROUTEWISE_LIVE_RAIL_ENABLED')!='1':
        raise RailLiveDisabled('Live railway search disabled')
    path=os.getenv('ROUTEWISE_PROVIDER_LEDGER_DB')
    if not path:raise RailLiveDisabled('Persistent provider ledger path required')
    if not os.getenv('ROUTEWISE_RAIL_API_KEY'):
        raise RailLiveDisabled('Railway credential unavailable')
    ledger=PersistentCreditLedger(path,max_calls_per_search=20,max_credits_per_search=20,
                                  max_calls_daily=100,max_credits_daily=100,
                                  max_calls_monthly=1000,max_credits_monthly=1000)
    client=RailHttpClient(enabled=True,timeout_seconds=6)
    return RequestPlanner({'train':RailOperationProvider(client)},ledger,ttl_seconds=30)

def run_rail_mvp(*,origin,destination,travel_date,travel_class='3A',quota='GN',
                 allow_rac=False,max_candidates=2,planner=None,cancellation_now=None):
    station(origin);station(destination);token(travel_class);token(quota)
    if origin==destination:raise ValueError('Same station')
    if isinstance(travel_date,str):travel_date=date.fromisoformat(travel_date)
    if type(travel_date) is not date:raise ValueError('Invalid travel date')
    if type(allow_rac) is not bool or type(max_candidates) is not int or not 1<=max_candidates<=3:
        raise ValueError('Invalid railway search options')
    injected=planner is not None
    planner=planner if injected else _planner()
    result=compare_rail(planner,uuid4().hex,origin=origin,destination=destination,
                        travel_date=travel_date,travel_class=travel_class,quota=quota,
                        max_candidates=max_candidates,allow_rac=allow_rac,
                        fetch_cancellation=True,cancellation_now=cancellation_now,
                        diagnostic_categories=True)
    routes=[{'total_fare_inr':leg.fare_inr,'duration_minutes':int((leg.arrive-leg.depart).total_seconds()//60),
             'legs':[{'mode':'train','train_number':leg.train_number,'origin_terminal':leg.origin,
                      'destination_terminal':leg.destination,'departure':leg.depart.isoformat(),
                      'arrival':leg.arrive.isoformat(),'fare_inr':leg.fare_inr,
                      'status':leg.status,'travel_class':leg.travel_class,'quota':leg.quota}]} for leg in result.journeys]
    return {'data_mode':'OFFLINE_INJECTED' if injected else 'PROVIDER_QUOTE',
            'live_verified':False,'optimality_guaranteed':False,
            'search_scope':'DIRECT_RAIL_ONLY','routes':routes,
            'provider_calls':result.executed,'provider_incomplete':result.incomplete,
            'rejected':list(result.rejected),
            'note':'Cancellation and ticket quotes checked where available; booking is not guaranteed.'}
