"""Explicit, persistent-budgeted guard factory for controlled live research.

This does not enable or call providers. The caller must inject the returned
ProviderGuard into the existing coordinator and configure adapters separately.
"""
from .core.config import get_settings
from pathlib import Path
from .provider_guard import ProviderGuard, GuardPolicy
from .providers.persistent_budget import PersistentCreditLedger


def make_persistent_live_guard(*, ledger_path, search_id, enabled=False,
                               max_calls_per_search=12, max_calls_daily=60,
                               max_calls_monthly=600):
    if enabled is not True or not get_settings().routewise_live_enabled:
        raise ValueError('Explicit live opt-in required')
    path=Path(ledger_path)
    if not path.is_absolute() or not path.is_file():
        raise ValueError('Existing absolute SQLite ledger path required')
    if not isinstance(search_id,str) or not search_id.strip():
        raise ValueError('Nonempty search ID required')
    for value in (max_calls_per_search,max_calls_daily,max_calls_monthly):
        if type(value) is not int or value < 1:
            raise ValueError('Positive integer budget required')
    ledger=PersistentCreditLedger(path,
        max_calls_per_search=max_calls_per_search,
        max_credits_per_search=max_calls_per_search,
        max_calls_daily=max_calls_daily,
        max_credits_daily=max_calls_daily,
        max_calls_monthly=max_calls_monthly,
        max_credits_monthly=max_calls_monthly)
    policies={name:GuardPolicy(max_calls_per_window=3,window_seconds=60,
                              max_calls_per_session=max_calls_per_search)
              for name in ('rail','bus','kiwi')}
    return ProviderGuard(policies,enabled=True,persistent_ledger=ledger,
                         search_id=search_id)
