"""Opt-in Groq intent extraction. Never calls travel providers directly."""
from routewise.core.config import get_settings
import json
import os
import urllib.request
from routewise.conversation_agents import CITIES, MODES, interpret
from routewise.agent_intent_schema import validate_intent

ENDPOINT='https://api.groq.com/openai/v1/chat/completions'
ALLOWED={'origin','destination','departure_date','priority','allowed_modes','max_transfers','max_results','max_duration_minutes','max_fare_paise','allow_rac','allow_unknown_availability','arrive_by'}

class GroqIntentResolver:
    def __init__(self, request_fn=None, model=None):
        self.request_fn=request_fn or self._post
        self.model=model or get_settings().groq_model
    @staticmethod
    def _post(body):
        """Official SDK transport; no retries, no provider calls."""
        import os
        from groq import Groq
        key = get_settings().groq_api_key
        if not key:
            raise RuntimeError('GROQ_API_KEY missing')
        client = Groq(api_key=key.get_secret_value(), timeout=get_settings().routewise_groq_timeout_seconds, max_retries=0)
        response = client.chat.completions.create(**body)
        return response.model_dump(mode='json')
    def __call__(self,message,previous=None):
        if not get_settings().routewise_groq_enabled:
            raise RuntimeError('Groq disabled; set ROUTEWISE_GROQ_ENABLED=1 for opt-in LLM requests')
        if not isinstance(message,str) or not 0<len(message.strip())<=2000: raise ValueError('Invalid message')
        body={'model':self.model,'temperature':0,'max_completion_tokens':get_settings().routewise_groq_max_completion_tokens,
              'response_format':{'type':'json_object'},
              'messages':[{'role':'system','content':
                 'Extract Indian travel preferences as one JSON object. Keys only: origin, destination, departure_date (YYYY-MM-DD), priority (CHEAPEST or FASTEST), allowed_modes (TRAIN BUS FLIGHT array), max_transfers, max_results, max_duration_minutes, max_fare_paise, allow_rac, allow_unknown_availability, arrive_by (ISO 8601 with timezone). Omit unknown fields. Never invent fares, availability, trains or terminals. Return JSON only.'},
                 {'role':'user','content':json.dumps({'message':message,'previous_intent':previous or {}})}]}
        raw=self.request_fn(body)
        content=raw['choices'][0]['message']['content']
        candidate=json.loads(content)
        if not isinstance(candidate,dict): raise ValueError('LLM returned non-object')
        unknown=set(candidate)-ALLOWED
        if unknown: raise ValueError('LLM returned unsupported fields')
        merged=dict(previous or {})
        merged.update({k:v for k,v in candidate.items() if v is not None})
        # V2 registry validates location support.
        for key in ('origin','destination'):
            if merged.get(key):
                name=merged[key]
                if not isinstance(name,str) or not name.strip() or len(name.strip())>120:
                    raise ValueError('Invalid location')
                merged[key]=CITIES.get(name.strip().casefold(),name.strip())
        # Reuse existing deterministic validation and defaults; never trust raw LLM fields.
        return validate_intent(*interpret(message,merged))


# ROUTEWISE_AGENT_C1
class GroqMessageClassifier:
    """Classify message purpose only. Never execute travel tools."""
    def __init__(self,request_fn=None):
        self.request_fn=request_fn or GroqIntentResolver._post
    def __call__(self,message,previous=None):
        from routewise.conversation_agents import MessageClassification
        if not get_settings().routewise_groq_enabled:
            raise RuntimeError('Groq disabled')
        if not isinstance(message,str) or not 0<len(message.strip())<=2000:
            raise ValueError('Invalid message')
        body={'model':get_settings().groq_model,'temperature':0,
              'max_completion_tokens':get_settings().routewise_groq_max_completion_tokens,
              'response_format':{'type':'json_object'},
              'messages':[{'role':'system','content':
                'Classify the user message purpose only. Return exactly one JSON object with keys message_type, subject, reference_id, confidence. message_type: NEW_SEARCH, REFINE_SEARCH, EVIDENCE_QUESTION, CLARIFICATION, UNKNOWN. subject: TRAIN, ROUTE, PROVIDER, NONE. confidence: HIGH or LOW. reference_id: 5-digit train number if explicitly present, otherwise null. Never invent a train number or travel facts. Use EVIDENCE_QUESTION for questions about previous results; NEW_SEARCH or REFINE_SEARCH for travel changes. JSON only.'},
                {'role':'user','content':json.dumps({'message':message,'has_previous_intent':bool(previous)})}] }
        raw=self.request_fn(body)
        candidate=json.loads(raw['choices'][0]['message']['content'])
        parsed=MessageClassification.model_validate(candidate)
        if parsed.reference_id is not None:
            import re
            if parsed.subject!='TRAIN' or not re.fullmatch(r'[0-9]{5}',parsed.reference_id) or parsed.reference_id not in message:
                raise ValueError('Unsupported or invented reference')
        return parsed
