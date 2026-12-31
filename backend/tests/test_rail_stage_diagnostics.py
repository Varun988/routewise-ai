from types import SimpleNamespace
from routewise.provider_adapters import (
    IncompleteRailInventory,RailLookupIncomplete,RailScheduleInvalid,RailFareInvalid,
    RailAvailabilityInvalid,RailLegInvalid,RailPreviewRejected,RailCandidateRejected,
    _classify_rail_incompleteness)

def check(reason,expected,incomplete=False):
    comparison=SimpleNamespace(incomplete=incomplete)
    batch=SimpleNamespace(rejected=(('12345',reason),))
    cls=_classify_rail_incompleteness(comparison,batch)
    assert cls is expected and issubclass(cls,IncompleteRailInventory)

def test_stage_categories():
    check('provider incomplete',RailLookupIncomplete)
    check('validation failed:SCHEDULE',RailScheduleInvalid)
    check('validation failed:FARE',RailFareInvalid)
    check('validation failed:AVAILABILITY',RailAvailabilityInvalid)
    check('validation failed:LEG_COMPOSITION',RailLegInvalid)
    check('preview validation failed',RailPreviewRejected)

def test_comparison_incomplete_overrides_other_reasons():
    check('validation failed:FARE',RailLookupIncomplete,incomplete=True)

def test_unknown_reasons_fail_closed():
    check('validation failed',RailCandidateRejected)
    check('cancellation unverified or affecting',RailCandidateRejected)
