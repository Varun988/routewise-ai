from datetime import date, datetime, timedelta, timezone
import pytest
from routewise.location_registry import Stop, LocationRegistry
from routewise.bus_identity_bridge import BusPointResolver, BusIdentityError, make_identity_aware_bus_search
from routewise.location_pipeline_bridge import canonicalize_previews
from routewise.option_previews import OptionPreview
from routewise.multimodal import Mode

T = datetime(2027, 1, 20, 10, tzinfo=timezone(timedelta(hours=5, minutes=30)))
D = date(2027, 1, 20)

def registry():
    return LocationRegistry('v1', [
        Stop('bus:AMD:PALDI', 'Ahmedabad', 'BUS', 'AMD_PALDI', 'Paldi'),
        Stop('bus:BOM:BORIVALI', 'Mumbai', 'BUS', 'BOM_BORIVALI', 'Borivali'),
        Stop('rail:ADI', 'Ahmedabad', 'TRAIN', 'ADI', 'Ahmedabad Junction')])

def resolver():
    return BusPointResolver(registry(), {
        ('Ahmedabad', 'Paldi'): 'bus:AMD:PALDI',
        ('Mumbai', 'Borivali'): 'bus:BOM:BORIVALI'})

def preview(origin='Ahmedabad::Paldi', destination='Mumbai::Borivali'):
    return OptionPreview(Mode.BUS, 'ABHIBUS_MCP', 'B1:seat:1', origin, destination,
                         T, T+timedelta(hours=7), 120000, T,
                         availability_status='UNCONFIRMED', data_mode='SEAT_QUOTE_UNVERIFIED')

def test_registered_bus_points_canonicalize_to_exact_stops():
    r = resolver()
    item = canonicalize_previews([r.normalize(preview())], r.registry)[0]
    assert (item.origin_stop, item.destination_stop) == ('bus:AMD:PALDI','bus:BOM:BORIVALI')
    assert not item.verified and not item.booking_guaranteed

def test_unknown_point_fails_closed():
    with pytest.raises(BusIdentityError, match='Unregistered'):
        resolver().normalize(preview(origin='Ahmedabad::Unknown'))

def test_wrong_mode_or_city_mapping_rejected():
    with pytest.raises(BusIdentityError):
        BusPointResolver(registry(), {('Ahmedabad','Paldi'):'rail:ADI'})
    with pytest.raises(BusIdentityError):
        BusPointResolver(registry(), {('Mumbai','Paldi'):'bus:AMD:PALDI'})

def test_duplicate_normalized_keys_rejected():
    with pytest.raises(BusIdentityError, match='Duplicate'):
        BusPointResolver(registry(), {('Ahmedabad','Paldi'):'bus:AMD:PALDI',
                                      ('ahmedabad','paldi'):'bus:AMD:PALDI'})

def test_adapter_wrapper_preserves_unverified_status():
    r = resolver()
    search = make_identity_aware_bus_search(lambda **kwargs: [preview()], r)
    item = search(origin='AMD_PALDI',destination='BOM_BORIVALI',journey_date=D)[0]
    assert (item.origin_stop,item.destination_stop)==('AMD_PALDI','BOM_BORIVALI')
    assert item.availability_status == 'UNCONFIRMED'

def test_non_abhibus_preview_rejected():
    from dataclasses import replace
    with pytest.raises(BusIdentityError):
        resolver().normalize(replace(preview(), provider='UNKNOWN'))
