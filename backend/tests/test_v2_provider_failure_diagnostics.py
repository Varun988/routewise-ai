from types import SimpleNamespace
from routewise.api.v2 import _safe_provider_failure_types

def test_aggregates_only_failed_exception_types():
    outcomes=[SimpleNamespace(status='FAILED',error_type='IncompleteRailInventory'),
              SimpleNamespace(status='FAILED',error_type='IncompleteRailInventory'),
              SimpleNamespace(status='FAILED',error_type='RailAdapterConfigurationError'),
              SimpleNamespace(status='OK',error_type='Ignored')]
    assert _safe_provider_failure_types(outcomes)=={
        'IncompleteRailInventory':2,'RailAdapterConfigurationError':1}

def test_redacts_unexpected_type_values():
    outcomes=[SimpleNamespace(status='FAILED',error_type='key=secret'),
              SimpleNamespace(status='FAILED',error_type=None)]
    assert _safe_provider_failure_types(outcomes)=={'UNKNOWN':2}

def test_empty_and_success_only():
    assert _safe_provider_failure_types([])=={}
    assert _safe_provider_failure_types([SimpleNamespace(status='OK')])=={}
