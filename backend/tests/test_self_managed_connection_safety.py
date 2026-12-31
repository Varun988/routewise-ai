from routewise.conditional_route_candidates import passes_self_managed_safety_screen


def check(gap, required=160, reasons=None):
    return [{'reasons': reasons if reasons is not None else ['EXPLICIT_LOCAL_TRANSFER_REQUIRED'],
             'connection_gap_minutes':gap,
             'minimum_known_buffer_minutes':required}]


def test_five_minutes_for_local_travel_rejected():
    assert not passes_self_managed_safety_screen(check(165))


def test_larger_window_remains_conditional_eligible():
    assert passes_self_managed_safety_screen(check(315))
    assert passes_self_managed_safety_screen(check(445))


def test_known_hard_failure_remains_rejected():
    assert not passes_self_managed_safety_screen(check(315,reasons=[
        'EXPLICIT_LOCAL_TRANSFER_REQUIRED','WAIT_EXCEEDS_POLICY']))


def test_missing_duration_fails_closed():
    assert not passes_self_managed_safety_screen([{
        'reasons':['EXPLICIT_LOCAL_TRANSFER_REQUIRED']}])
