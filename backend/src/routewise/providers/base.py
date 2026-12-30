from abc import ABC, abstractmethod
from .models import RailQuery, RailQuote

class ProviderError(RuntimeError):
    pass

class RailProvider(ABC):
    @abstractmethod
    def quote(self, query: RailQuery) -> RailQuote:
        raise NotImplementedError
