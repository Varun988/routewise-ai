"""Benchmark local candidate selection against exhaustive SYNTHETIC inventory."""
from datetime import date
from time import perf_counter
from .terminal_planner import search

def _key(leg):
    return (leg.get('service_id') or f"LOCAL:{leg['origin_terminal']}:{leg['destination_terminal']}", leg['departure'])

def benchmark(day:date=date(2027,1,5),candidate_limit:int=2,api_budget:int=4,estimate_bias:dict|None=None):
    if candidate_limit<0 or api_budget<0:raise ValueError('Limits must be nonnegative')
    start=perf_counter()
    all_routes=search(day)
    exhaustive_ms=round((perf_counter()-start)*1000,3)
    # Estimated costs may be wrong; intentionally simulate a provider pricing surprise.
    bias=estimate_bias or {}
    def estimate(route):
        return sum(l['fare_inr']+bias.get(l.get('service_id',''),0) for l in route['legs'])
    ranked=sorted(all_routes,key=lambda r:(estimate(r),r['duration_minutes']))
    checked=[]; cache=set()
    for route in ranked[:candidate_limit]:
        new={_key(l) for l in route['legs'] if l['kind']=='INTERCITY'}-cache
        if len(cache)+len(new)>api_budget:continue
        cache.update(new)
        checked.append(route)
    best_exhaustive=min((r['total_fare_inr'] for r in all_routes),default=None)
    best_checked=min((r['total_fare_inr'] for r in checked),default=None)
    return {'synthetic_only':True,'candidate_count':len(all_routes),'checked_count':len(checked),
            'unique_inventory_lookups':len(cache),'api_budget':api_budget,
            'exhaustive_best_inr':best_exhaustive,'selected_best_inr':best_checked,
            'regret_inr':None if best_checked is None or best_exhaustive is None else best_checked-best_exhaustive,
            'exhaustive_enumeration_ms':exhaustive_ms,'global_optimality_claim':False}

if __name__=='__main__':
    from pprint import pprint
    print('Baseline:');pprint(benchmark())
    print('Misleading estimates:');pprint(benchmark(estimate_bias={'SBC-ADI':4000}))
