"""ROUTEWISE_AGENT_C3: facts are rendered deterministically from V2."""
from routewise.conversation_agents import explain

NOTICE=' Availability and booking are not guaranteed. Local transfers may be unpriced. Global optimality is not guaranteed.'

def result_facts(result):
    if not isinstance(result,dict):return {}
    routes=result.get('routes') if isinstance(result.get('routes'),list) else []
    conditional=result.get('conditional_routes') if isinstance(result.get('conditional_routes'),list) else []
    facts={'F1':f'The search returned {len(routes)} standard route(s) and {len(conditional)} conditional self-managed route(s).'}
    for i,r in enumerate(routes[:3],1):
        if not isinstance(r,dict):continue
        fare=r.get('total_fare_paise')
        if type(fare) is int and fare>=0:facts[f'F{i*2}']=f'Route {i} has a listed fare of INR {fare/100:,.2f}.'
        duration=r.get('duration_minutes')
        if type(duration) is int and duration>=0:facts[f'F{i*2+1}']=f'Route {i} has a listed duration of {duration//60}h {duration%60}m.'
    provider=result.get('provider_coverage')
    counts=provider.get('outcome_counts') if isinstance(provider,dict) else None
    failed=counts.get('FAILED') if isinstance(counts,dict) else None
    if type(failed) is int and failed>0:facts['F9']=f'{failed} provider query result(s) failed. This does not establish no services exist.'
    if conditional:facts['F10']='Conditional connections are self-managed and not guaranteed.'
    return facts

def grounded_result_explanation(message,result,narrator):
    facts=result_facts(result)
    if not facts:return explain(result)
    ids=narrator(message,facts)
    if not isinstance(ids,list) or not 1<=len(ids)<=6 or len(set(map(str,ids)))!=len(ids) or any(type(x) is not str or x not in facts for x in ids):
        raise ValueError('Invalid fact selection')
    return ' '.join(facts[i] for i in ids)+NOTICE
