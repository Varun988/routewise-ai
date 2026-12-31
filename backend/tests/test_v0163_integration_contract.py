"""v0.16.3 architecture guardrails; no provider calls."""
from pathlib import Path

def test_system_a_shortlists_before_research():
    text=(Path(__file__).resolve().parents[1]/'src/routewise/api/system_a_integration.py').read_text()
    assert 'discover_candidate_network(' in text
    assert 'for edge in shortlisted.edges:' in text

def test_live_rail_requires_absolute_existing_ledger():
    text=(Path(__file__).resolve().parents[1]/'src/routewise/api/live_startup.py').read_text()
    assert 'Path(ledger_path).is_absolute()' in text
    assert 'Path(ledger_path).is_file()' in text
