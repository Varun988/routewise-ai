"""Process-local, offline-first provider execution guard.

Executor must be injected. This is NOT a distributed rate limiter and does
not provide network timeouts. Do not enable unrestricted public live use.
"""
from dataclasses import dataclass
from collections import deque
from time import monotonic
from contextlib import contextmanager
from contextvars import ContextVar
from threading import RLock
from time import sleep, monotonic
from uuid import uuid4
from .provider_query_planner import ProviderQuery


class GuardError(RuntimeError):
    pass


@dataclass(frozen=True)
class GuardPolicy:
    max_calls_per_window: int = 3
    window_seconds: float = 60.0
    cache_ttl_seconds: float = 120.0
    failure_threshold: int = 3
    cooldown_seconds: float = 60.0
    max_calls_per_session: int = 20

    def __post_init__(self):
        for name in ('max_calls_per_window', 'failure_threshold', 'max_calls_per_session'):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError('Invalid ' + name)
        for name in ('window_seconds', 'cache_ttl_seconds', 'cooldown_seconds'):
            value = getattr(self, name)
            if type(value) not in (float, int) or not 0 < value <= 86400:
                raise ValueError('Invalid ' + name)


@dataclass(frozen=True)
class GuardResult:
    value: object
    from_cache: bool


class ProviderGuard:
    def __init__(self, policies, *, enabled=False, clock=monotonic,
                 persistent_ledger=None, search_id=None, persistent_providers=None,
                 inventory_cache=None):
        if type(enabled) is not bool or not callable(clock):
            raise ValueError('Invalid guard configuration')
        if not isinstance(policies, dict) or not policies or any(
            not isinstance(key, str) or not isinstance(value, GuardPolicy)
            for key, value in policies.items()
        ):
            raise ValueError('Provider policies required')
        if (persistent_ledger is None) != (search_id is None):
            raise ValueError('Ledger and search_id must be configured together')
        if persistent_ledger is not None:
            from .providers.persistent_budget import PersistentCreditLedger
            if not isinstance(persistent_ledger, PersistentCreditLedger):
                raise ValueError('PersistentCreditLedger required')
            if not isinstance(search_id, str) or not search_id.strip():
                raise ValueError('Nonempty search_id required')
        if persistent_providers is not None:
            if (persistent_ledger is None or not isinstance(persistent_providers, (set, frozenset))
                    or not persistent_providers or not persistent_providers.issubset(policies)):
                raise ValueError('Invalid persistent provider selection')
        self.persistent_providers = (frozenset(persistent_providers) if persistent_providers is not None
                                     else frozenset(policies))
        self._request_search_id = ContextVar('routewise_search_' + str(id(self)), default=None)
        self.persistent_ledger = persistent_ledger
        self.search_id = search_id
        self.policies = dict(policies)
        self.enabled = enabled
        self.clock = clock
        self.calls = {name: deque() for name in policies}
        self.total = {name: 0 for name in policies}
        self.failures = {name: 0 for name in policies}
        self.open_until = {name: 0.0 for name in policies}
        self.cache = {}
        if inventory_cache is not None:
            from .inventory_cache_store import SQLiteInventoryCache
            if not isinstance(inventory_cache, SQLiteInventoryCache):
                raise ValueError("SQLiteInventoryCache required")
        self.inventory_cache = inventory_cache
        # Conservative process-local serialization; slow executors reduce throughput.
        self._run_lock = RLock()

    @contextmanager
    def search_scope(self, search_id):
        if not isinstance(search_id, str) or not search_id.strip():
            raise ValueError('Nonempty search ID required')
        token = self._request_search_id.set(search_id)
        try:
            yield self
        finally:
            self._request_search_id.reset(token)

    def run(self, provider, query, executor):
        # One guard instance: prevent duplicate paid calls and counter races.
        with self._run_lock:
            if (self.inventory_cache is None or provider == 'rail' or not self.enabled or
                    provider not in self.policies or not isinstance(query, ProviderQuery) or
                    not callable(executor)):
                return self._run_locked(provider, query, executor)
            if self.clock() < self.open_until[provider]:
                raise GuardError('Circuit open')
            store = self.inventory_cache
            try:
                cached = store.get(provider, query)
            except (ValueError, OSError, __import__('sqlite3').Error):
                cached = None
            if cached is not None:
                return GuardResult(cached, True)
            owner = uuid4().hex
            try:
                won = store.try_claim(provider, query, owner, lease_seconds=120)
            except (ValueError, OSError, __import__('sqlite3').Error) as exc:
                raise GuardError('Query coordination unavailable') from exc
            if not won:
                deadline = monotonic() + 2.0
                while monotonic() < deadline:
                    sleep(0.05)
                    if self.clock() < self.open_until[provider]:
                        raise GuardError('Circuit open')
                    try:
                        cached = store.get(provider, query)
                    except (ValueError, OSError, __import__('sqlite3').Error):
                        cached = None
                    if cached is not None:
                        return GuardResult(cached, True)
                # Fail closed rather than executing a duplicate paid request.
                raise GuardError('Provider query in progress')
            try:
                cached = store.get(provider, query)
                if cached is not None:
                    return GuardResult(cached, True)
                return self._run_locked(provider, query, executor, lease_owner=owner)
            finally:
                store.release_claim(provider, query, owner)

    def _run_locked(self, provider, query, executor, *, lease_owner=None):
        if not self.enabled:
            raise GuardError('Provider execution disabled')
        if provider not in self.policies:
            raise GuardError('Unknown provider')
        if not isinstance(query, ProviderQuery) or not callable(executor):
            raise GuardError('Invalid query or executor')
        policy = self.policies[provider]
        now = self.clock()
        key = (provider, query.mode, query.origin, query.destination, query.journey_date)
        # A circuit breaker must take precedence over stale or cached data.
        if now < self.open_until[provider]:
            raise GuardError('Circuit open')
        # Persistent hits precede credit reservation, but not the circuit breaker.
        if self.inventory_cache is not None and provider != "rail":
            try:
                persistent = self.inventory_cache.get(provider, query)
            except (ValueError, OSError, __import__("sqlite3").Error):
                persistent = None
            if persistent is not None:
                return GuardResult(persistent, True)
            # In-memory entries cannot outlive persistent freshness policy.
            self.cache.pop(key, None)
        cached = self.cache.get(key)
        if cached is not None:
            expiry, value = cached
            if now < expiry:
                return GuardResult(value, True)
            del self.cache[key]
        history = self.calls[provider]
        while history and now - history[0] >= policy.window_seconds:
            history.popleft()
        if self.total[provider] >= policy.max_calls_per_session:
            raise GuardError('Session budget exhausted')
        if len(history) >= policy.max_calls_per_window:
            raise GuardError('Rate limit reached')
        # Persist the reservation after cache/rate checks but before execution.
        # SQLite BEGIN IMMEDIATE makes this atomic across processes.
        # Failed external calls still consume their reserved credit.
        if self.persistent_ledger is not None and provider in self.persistent_providers:
            self.persistent_ledger.reserve(self._request_search_id.get() or self.search_id, 1, provider=provider)
        history.append(now)
        self.total[provider] += 1
        try:
            value = executor(query)
        except Exception:
            self.failures[provider] += 1
            if self.failures[provider] >= policy.failure_threshold:
                self.open_until[provider] = now + policy.cooldown_seconds
            raise
        self.failures[provider] = 0
        self.open_until[provider] = 0.0
        if self.inventory_cache is not None and provider != "rail":
            # Only validated, nonempty OptionPreview batches are durable.
            from .option_previews import OptionPreview
            if isinstance(value, (tuple, list)) and value and all(
                    isinstance(item, OptionPreview) for item in value):
                try:
                    self.inventory_cache.put(provider, query, tuple(value), claim_owner=lease_owner)
                except (ValueError, OSError, __import__("sqlite3").Error):
                    # Cache failure must not turn a successful paid query into failure.
                    pass
        self.cache[key] = (now + policy.cache_ttl_seconds, value)
        return GuardResult(value, False)
