from dataclasses import dataclass

class BudgetExceeded(RuntimeError):
    pass

@dataclass
class RequestBudget:
    max_calls: int
    used: int = 0

    def __post_init__(self):
        if self.max_calls < 0 or self.used < 0 or self.used > self.max_calls:
            raise ValueError('Invalid request budget')

    def consume(self):
        if self.used >= self.max_calls:
            raise BudgetExceeded('Provider request budget exhausted')
        self.used += 1
