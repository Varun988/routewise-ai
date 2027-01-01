"""C4 classifier fix regression; entirely offline."""
import json
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from routewise.conversation_agents import evidence_question,deterministic_classification
from routewise.groq_intent import GroqMessageClassifier

@pytest.fixture(autouse=True)
def enabled(monkeypatch):
    import routewise.groq_intent as m
    monkeypatch.setattr(m,'get_settings',lambda:SimpleNamespace(routewise_groq_enabled=True,groq_model='offline',routewise_groq_max_completion_tokens=256))

def classify(ref):
    data={'message_type':'EVIDENCE_QUESTION','subject':'TRAIN','reference_id':ref,'confidence':'HIGH'}
    return GroqMessageClassifier(request_fn=lambda body:{'choices':[{'message':{'content':json.dumps(data)}}]})

def test_numeric_id_normalized_if_user_mentioned():
    result=classify(12958)('Why did you leave out train 12958?',{})
    assert result.reference_id=='12958'

def test_numeric_id_not_mentioned_rejected():
    with pytest.raises((ValidationError,ValueError)):
        classify(12959)('Why did you leave out train 12958?',{})

@pytest.mark.parametrize('value',[True,12958.0,999,100000])
def test_other_types_and_ranges_rejected(value):
    with pytest.raises((ValidationError,ValueError)):
        classify(value)('Why did you leave out train 12958?',{})

def test_natural_train_question_is_evidence_not_search():
    text='Why did you leave out train 12958?'
    assert evidence_question(text)==('train','12958')
    assert deterministic_classification(text).message_type=='EVIDENCE_QUESTION'

def test_refinement_not_reclassified():
    assert evidence_question('Remove train mode from my journey') is None
