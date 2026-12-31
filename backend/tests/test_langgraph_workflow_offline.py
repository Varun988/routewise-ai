from routewise.langgraph_workflow import build_graph

def test_langgraph_safe_and_refine():
    g=build_graph()
    r=g.invoke({'message':'Bangalore to Delhi on 2027-01-05 cheapest no waitlist','execute_search':False})
    assert r['status']=='READY' and r['searched'] is False
    assert r['intent']['origin']=='Bengaluru'
    f=g.invoke({'message':'fastest under 24 hours','previous_intent':r['intent'],'execute_search':False})
    assert f['status']=='READY' and f['intent']['priority']=='FASTEST'
    assert f['intent']['max_duration_minutes']==1440

def test_research_requires_injected_callback():
    g=build_graph()
    r=g.invoke({'message':'Bangalore to Delhi on 2027-01-05','execute_search':True})
    assert r['status']=='SEARCH_NOT_CONFIGURED' and r['searched'] is False
    calls=[]
    def fake(intent):
        calls.append(intent)
        return {'routes':[],'conditional_routes':[],'search_coverage':{'optimality_guaranteed':False}}
    r=build_graph(fake).invoke({'message':'Bangalore to Delhi on 2027-01-05','execute_search':True})
    assert r['status']=='RESULTS' and r['searched'] is True and len(calls)==1
