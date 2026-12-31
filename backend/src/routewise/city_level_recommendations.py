"""City-level intercity recommendations from real normalized inventory only.
Local transfers are neither routed nor priced; such connections remain unverified.
This is a supplemental candidate view, not verified itinerary construction.
"""
from datetime import timedelta

def build_city_candidates(previews, registry, origin, destination, *, max_legs=3,
                          max_results=10, cross_stop_buffer_minutes=0):
    if not 1 <= max_legs <= 4 or not 1 <= max_results <= 10:
        raise ValueError('Invalid candidate limits')
    if not 0 <= cross_stop_buffer_minutes <= 1440:
        raise ValueError('Invalid buffer')
    def city(name):
        try:return registry.stop(name).city.casefold()
        except ValueError:return registry.city(name)
    start,goal=city(origin),city(destination)
    if start==goal:return ()
    legs=[]
    for p in tuple(previews)[:1000]:
        try:
            a=registry.stop(p.origin_stop).city.casefold()
            b=registry.stop(p.destination_stop).city.casefold()
            if a==b or p.arrival<=p.departure or p.fare_paise<0:continue
            if p.availability_status in ('WAITLIST','WL','UNAVAILABLE','CANCELLED'):continue
            legs.append((a,b,p))
        except (ValueError,AttributeError,TypeError):continue
    by_city={}
    for a,b,p in legs:by_city.setdefault(a,[]).append((b,p))
    for options in by_city.values():options.sort(key=lambda t:(t[1].fare_paise,t[1].departure))
    results=[];expansions=0
    def visit(current,chosen,visited,price,unverified):
        nonlocal expansions
        if len(chosen)>=max_legs or expansions>=5000:return
        for next_city,p in by_city.get(current,[])[:100]:
            if expansions>=5000:return
            expansions+=1
            if next_city in visited:continue
            local=False
            if chosen:
                prev=chosen[-1]
                local=prev.destination_stop.casefold()!=p.origin_stop.casefold()
                minimum=cross_stop_buffer_minutes if local else 0
                if p.departure<prev.arrival+timedelta(minutes=minimum):continue
            new=(*chosen,p)
            new_price=price+p.fare_paise
            needs_local=unverified or local
            if next_city==goal:
                results.append((new_price,new,needs_local))
            else:visit(next_city,new,visited|{next_city},new_price,needs_local)
    visit(start,(),{start},0,False)
    results.sort(key=lambda r:(r[0],r[1][-1].arrival-r[1][0].departure,len(r[1])))
    output=[];seen=set()
    for price,items,local in results:
        key=tuple((x.mode.value,x.provider,x.service_id,x.departure,x.arrival) for x in items)
        if key in seen:continue
        seen.add(key)
        output.append({'intercity_fare_paise':price,
                       'duration_minutes':int((items[-1].arrival-items[0].departure).total_seconds()//60),
                       'local_transport_included':False,
                       'local_transfer_may_be_required':local,
                       'connection_feasibility_verified':False,
                       'live_itinerary_verified':False,
                       'data_mode':'PROVIDER_INVENTORY_CITY_CANDIDATE',
                       'legs':[{'mode':x.mode.value,'provider':x.provider,'service_id':x.service_id,
                                'origin_stop':x.origin_stop,'destination_stop':x.destination_stop,
                                'departure':x.departure.isoformat(),'arrival':x.arrival.isoformat(),
                                'fare_paise':x.fare_paise,'availability':x.availability_status,
                                'data_mode':x.data_mode} for x in items]})
        if len(output)>=max_results:break
    return tuple(output)


def build_preferred_city_candidates(previews, registry, origin, destination, *,
                                    preferences=None, max_results=10,
                                    cross_stop_buffer_minutes=180):
    """Rank intercity-only city candidates under TravelPreferences.

    These are unverified candidates, not confirmed or door-to-door journeys.
    Cross-stop buffer is a conservative heuristic, not local routing.
    """
    from .journey_preferences import TravelPreferences, _acceptable
    if preferences is None:
        preferences = TravelPreferences()
    if not isinstance(preferences, TravelPreferences):
        raise ValueError('TravelPreferences required')
    if type(max_results) is not int or not 1 <= max_results <= 10:
        raise ValueError('Invalid result limit')
    # Filter BEFORE bounded enumeration, so disallowed cheap legs do not crowd
    # out valid candidates. Keep the existing city candidate builder authoritative.
    usable = tuple(p for p in previews if _acceptable(p, preferences))
    candidates = build_city_candidates(
        usable, registry, origin, destination,
        max_legs=preferences.max_transfers + 1,
        max_results=10,
        cross_stop_buffer_minutes=cross_stop_buffer_minutes)
    filtered = []
    for candidate in candidates:
        if preferences.max_fare_paise is not None and candidate['intercity_fare_paise'] > preferences.max_fare_paise:
            continue
        if preferences.max_duration_minutes is not None and candidate['duration_minutes'] > preferences.max_duration_minutes:
            continue
        if preferences.arrive_by is not None:
            from datetime import datetime
            if datetime.fromisoformat(candidate['legs'][-1]['arrival']) > preferences.arrive_by:
                continue
        filtered.append(candidate)
    if preferences.priority == 'FASTEST':
        filtered.sort(key=lambda c: (c['duration_minutes'], c['intercity_fare_paise'], len(c['legs'])))
    # The base builder already sorts by cheapest; maintain its ordering otherwise.
    return tuple(filtered[:max_results])
