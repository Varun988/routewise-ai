from .request_planner import Lookup
from .base import ProviderError
from types import SimpleNamespace

class PlannedClient:
    def __init__(self,mode,planner,search_id,max_calls=None):
        self.mode=mode;self.planner=planner;self.search_id=search_id;self.calls=0;self.incomplete=False
        self.max_calls=max_calls;self.seen=set()
    def quote(self,query):
        key=Lookup(self.mode,query)
        if key not in self.seen and self.max_calls is not None and self.calls>=self.max_calls:
            self.incomplete=True
            from .budget import BudgetExceeded
            raise BudgetExceeded('Per-mode provider budget exhausted')
        batch=self.planner.execute(self.search_id,[key])
        self.calls+=batch.executed
        if batch.executed or key in batch.quotes:self.seen.add(key)
        if key in batch.errors:
            self.incomplete=True
            raise ProviderError(batch.errors[key])
        return SimpleNamespace(quote=batch.quotes[key])
