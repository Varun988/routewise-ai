"""Single conservative live railway budget policy, shared by entry points.

The persistent ledger remains authoritative; this module does not modify it.
"""
from pathlib import Path
from .persistent_budget import PersistentCreditLedger

RAIL_CALLS_PER_SEARCH = 12
RAIL_CREDITS_PER_SEARCH = 12
RAIL_CALLS_DAILY = 60
RAIL_CREDITS_DAILY = 60
RAIL_CALLS_MONTHLY = 600
RAIL_CREDITS_MONTHLY = 600


def make_live_rail_ledger(path):
    file = Path(path)
    if not file.is_absolute() or not file.is_file():
        raise ValueError('Live rail requires an existing absolute ledger path')
    return PersistentCreditLedger(
        file,
        max_calls_per_search=RAIL_CALLS_PER_SEARCH,
        max_credits_per_search=RAIL_CREDITS_PER_SEARCH,
        max_calls_daily=RAIL_CALLS_DAILY,
        max_credits_daily=RAIL_CREDITS_DAILY,
        max_calls_monthly=RAIL_CALLS_MONTHLY,
        max_credits_monthly=RAIL_CREDITS_MONTHLY,
    )
