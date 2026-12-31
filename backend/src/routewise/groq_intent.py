"""Opt-in Groq intent extraction. Never calls travel providers directly."""
import json
import os
import urllib.request
from routewise.conversation_agents import CITIES, MODES, interpret

ENDPOINT='https://api.groq.com/openai/v1/chat/completions'
ALLOWED={'origin','destination','departure_date','priority','allowed_modes','max_transfers','max_results','max_duration_minutes','max_fare_paise','allow_rac','allow_unknown_availability'}

class GroqIntentResolver:
    def __init__(self, request_fn=None, model=None):
        self.request_fn=request_fn or self._post
        self.model=model or os.getenv('GROQ_MODEL','openai/gpt-oss-120b')
    @staticmethod
    def _post(body):
        """Official SDK transport; no retries, no provider calls."""
        import os
        from groq import Groq
        key = os.getenv('GROQ_API_KEY')
        if not key:
            raise RuntimeError('GROQ_API_KEY missing')
        client = Groq(api_key=key, timeout=20, max_retries=0)
        response = client.chat.completions.create(**body)
        return response.model_dump(mode='json')
    def __call__(self,message,previous=None):
        if not os.getenv('ROUTEWISE_GROQ_ENABLED')=='1':
            raise RuntimeError('Groq disabled; set ROUTEWISE_GROQ_ENABLED=1 for opt-in LLM requests')
        if len(message)>2000: raise ValueError('Message too long')
        body={'model':self.model,'temperature':0,'max_completion_tokens':300,
              'response_format':{'type':'json_object'},
              'messages':[{'role':'system','content':
                 'Extract Indian travel preferences as one JSON object. Keys only: origin, destination, departure_date (YYYY-MM-DD), priority (CHEAPEST or FASTEST), allowed_modes (TRAIN BUS FLIGHT array), max_transfers, max_results, max_duration_minutes, max_fare_paise, allow_rac, allow_unknown_availability. Omit unknown fields. Never invent fares, availability, trains or terminals. Return JSON only.'},
                 {'role':'user','content':json.dumps({'message':message,'previous_intent':previous or {}})}]}
        raw=self.request_fn(body)
        content=raw['choices'][0]['message']['content']
        candidate=json.loads(content)
        if not isinstance(candidate,dict): raise ValueError('LLM returned non-object')
        unknown=set(candidate)-ALLOWED
        if unknown: raise ValueError('LLM returned unsupported fields')
        merged=dict(previous or {})
        merged.update({k:v for k,v in candidate.items() if v is not None})
        if merged.get('origin') and merged['origin'].lower() not in CITIES: raise ValueError('Unknown origin; clarification required')
        if merged.get('destination') and merged['destination'].lower() not in CITIES: raise ValueError('Unknown destination; clarification required')
        for key in ('origin','destination'):
            if merged.get(key): merged[key]=CITIES[merged[key].lower()]
        # Reuse existing deterministic validation and defaults; never trust raw LLM fields.
        return interpret(message,merged)
