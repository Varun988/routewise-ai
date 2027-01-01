"""ROUTEWISE_AGENT_C5_1: per-request Groq SDK call budget, no global cross-user counter."""
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock

_budget=ContextVar('routewise_groq_turn_budget',default=None)

class GroqBudgetExceeded(RuntimeError):
    pass

class _Allowance:
    def __init__(self,limit):
        self.remaining=limit
        self.lock=Lock()
    def consume(self):
        with self.lock:
            if self.remaining<=0:raise GroqBudgetExceeded('Groq request budget exhausted')
            self.remaining-=1

@contextmanager
def groq_turn_budget(limit):
    if type(limit) is not int or not 1<=limit<=3:raise ValueError('Invalid Groq per-turn budget')
    token=_budget.set(_Allowance(limit))
    try:yield
    finally:_budget.reset(token)

def consume_groq_call():
    allowance=_budget.get()
    if allowance is not None:allowance.consume()
