from routewise.self_managed_transfer import classify_connection


def check(reasons, gap=300, required=160):
    return {'reasons':reasons,'connection_gap_minutes':gap,'required_connection_minutes':required}


def test_missing_local_transfer_stays_conditional_and_unpriced():
    result=classify_connection(check(['EXPLICIT_LOCAL_TRANSFER_REQUIRED']))
    assert result.status=='CONDITIONAL_SELF_MANAGED'
    assert result.schedule_feasible is False
    assert result.transfer_time_verified is False
    assert result.transfer_fare_included is False
    assert result.booking_guaranteed is False


def test_short_connection_remains_rejected():
    result=classify_connection(check(['EXPLICIT_LOCAL_TRANSFER_REQUIRED','INSUFFICIENT_CONNECTION_TIME'],65))
    assert result.status=='REJECTED'
    assert result.schedule_feasible is False


def test_wait_exceeding_policy_remains_rejected():
    result=classify_connection(check(['EXPLICIT_LOCAL_TRANSFER_REQUIRED','WAIT_EXCEEDS_POLICY'],900))
    assert result.status=='REJECTED'


def test_same_terminal_is_not_self_managed():
    result=classify_connection(check([]))
    assert result.status=='SCHEDULE_FEASIBLE_UNVERIFIED'
    assert result.verified_itinerary is False
