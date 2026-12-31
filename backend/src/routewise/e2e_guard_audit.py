"""Read-only audit of the existing guarded multimodal query plan and rail ledger."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import sqlite3


def summarize_plan(plan):
    """Report the actual planner's bounded/deduplicated queries; no new plan."""
    queries = tuple(plan.queries)
    keys = [(q.mode, q.origin, q.destination, q.journey_date) for q in queries]
    return {
        'query_count': len(queries),
        'unique_query_count': len(set(keys)),
        'deduplicated': len(keys) == len(set(keys)),
        'modes': sorted({q.mode for q in queries}),
        'truncated': bool(plan.truncated),
        'provider_calls_made_by_audit': 0,
        'research_inventory_verified_by_audit': False,
    }


def audit_rail_ledger(path, *, day=None, limit=60):
    """Inspect existing reservations without modifying or resetting credits."""
    file = Path(path).resolve()
    if not file.is_file():
        raise ValueError('Existing railway ledger required')
    if day is None:
        day = datetime.now(timezone.utc).date().isoformat()
    with sqlite3.connect(file.as_uri() + '?mode=ro', uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        cols = {row[1] for row in db.execute('PRAGMA table_info(reservations)')}
        if not {'provider', 'day', 'month', 'credits', 'search_id'} <= cols:
            raise ValueError('Unsupported reservation ledger schema')
        daily = db.execute(
            'SELECT COUNT(*), COALESCE(SUM(credits),0), COUNT(DISTINCT search_id) '
            'FROM reservations WHERE provider=? AND day=?', ('train', day)).fetchone()
        monthly = db.execute(
            'SELECT COUNT(*), COALESCE(SUM(credits),0) FROM reservations '
            'WHERE provider=? AND month=?', ('train', day[:7])).fetchone()
        grouped = db.execute(
            'SELECT search_id, COUNT(*), COALESCE(SUM(credits),0) FROM reservations '
            'WHERE provider=? AND day=? GROUP BY search_id ORDER BY COUNT(*) DESC LIMIT 10',
            ('train', day)).fetchall()
    return {
        'day_utc': day, 'daily_calls': daily[0], 'daily_credits': daily[1],
        'daily_distinct_search_ids': daily[2],
        'monthly_calls': monthly[0], 'monthly_credits': monthly[1],
        'daily_limit': limit, 'daily_budget_exhausted': daily[0] >= limit or daily[1] >= limit,
        'top_search_ids': [
            {'search_id': row[0], 'calls': row[1], 'credits': row[2]}
            for row in grouped
        ],
        'note': 'Reservations are not necessarily successful billable API responses; no rows were modified.',
    }
