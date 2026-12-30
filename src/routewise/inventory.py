from .models import Service

class MockInventory:
    """Replace with an authorized API adapter later. Counts unique lookups."""
    def __init__(self):
        self.cache: dict[str, tuple[int, str]] = {}
        self.calls = 0

    def quote(self, service: Service) -> tuple[int, str]:
        if service.id not in self.cache:
            self.calls += 1
            self.cache[service.id] = (service.quoted_fare, service.availability)
        return self.cache[service.id]
