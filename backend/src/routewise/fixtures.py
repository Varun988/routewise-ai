"""Synthetic sample inventory, NOT live travel data."""
from datetime import datetime, timedelta, date
from .models import Service

TEMPLATES = [
    # id, mode, from, to, departure day/hour/min, arrival day/hour/min, estimate, quote, status
    ('DIRECT', 'train', 'SBC', 'NZM', 0, 20, 0, 2, 5, 30, 4300, 4385, 'WAITLIST'),
    ('SBC-NGP', 'train', 'SBC', 'NGP', 0, 20, 0, 1, 14, 55, 2950, 3010, 'AVAILABLE'),
    ('NGP-NZM', 'train', 'NGP', 'NZM', 1, 18, 30, 2, 13, 0, 1700, 1760, 'AVAILABLE'),
    ('SBC-ADI', 'train', 'SBC', 'ADI', 0, 9, 0, 1, 8, 0, 1500, 1550, 'AVAILABLE'),
    ('ADI-NZM', 'train', 'ADI', 'NZM', 1, 11, 0, 2, 0, 0, 950, 990, 'AVAILABLE'),
    ('ADI-NZM-TIGHT', 'train', 'ADI', 'NZM', 1, 8, 20, 1, 23, 0, 650, 700, 'AVAILABLE'),
    ('SBC-BOM', 'flight', 'SBC', 'BOM', 0, 7, 0, 0, 9, 0, 2400, 2600, 'AVAILABLE'),
    ('BOM-NZM', 'flight', 'BOM', 'NZM', 0, 12, 0, 0, 14, 10, 2900, 3100, 'AVAILABLE'),
    ('SBC-HYD', 'bus', 'SBC', 'HYD', 0, 7, 0, 0, 18, 0, 800, 850, 'AVAILABLE'),
    ('HYD-NZM', 'train', 'HYD', 'NZM', 0, 21, 0, 2, 6, 0, 1900, 1950, 'RAC'),
    ('ADI-JAI', 'bus', 'ADI', 'JAI', 1, 12, 0, 1, 23, 0, 550, 600, 'AVAILABLE'),
    ('JAI-NZM', 'train', 'JAI', 'NZM', 2, 3, 0, 2, 9, 0, 400, 450, 'AVAILABLE'),
]

def fixtures(day: date) -> list[Service]:
    base = datetime.combine(day, datetime.min.time())
    return [Service(i, m, a, b, base+timedelta(days=dd, hours=dh, minutes=dm),
                    base+timedelta(days=ad, hours=ah, minutes=am), est, quote, status)
            for i,m,a,b,dd,dh,dm,ad,ah,am,est,quote,status in TEMPLATES]


# Explicit development-only synthetic inventory. Reuses V2's existing routing,
# provider coordination, normalization and connection validation.
def demo_v2_config(*, transfers=True, late_bus=False):
    from datetime import datetime, timedelta, timezone
    from routewise.api.v2 import V2Config
    from routewise.graph_discovery import NetworkEdge
    from routewise.location_registry import Stop, LocationRegistry
    from routewise.transfer_feasibility import LocalTransfer
    from routewise.provider_guard import ProviderGuard, GuardPolicy
    from routewise.option_previews import OptionPreview
    from routewise.multimodal import Mode
    from routewise.bus_v2_binding import with_validated_bus_search
    ist=timezone(timedelta(hours=5,minutes=30))
    def at(day,hour,minute=0):
        return datetime(2027,1,day,hour,minute,tzinfo=ist)
    stops=[
        Stop('rail:NDLS','Delhi','TRAIN','NDLS','New Delhi'),
        Stop('rail:ADI','Ahmedabad','TRAIN','ADI','Ahmedabad Junction'),
        Stop('bus:AMD:PALDI','Ahmedabad','BUS','AMD_PALDI','Paldi'),
        Stop('bus:BOM:BORIVALI','Mumbai','BUS','BOM_BORIVALI','Borivali'),
        Stop('air:BOM','Mumbai','FLIGHT','BOM','Mumbai Airport'),
        Stop('air:BLR','Bengaluru','FLIGHT','BLR','Bengaluru Airport')]
    links=[LocalTransfer('rail:ADI','bus:AMD:PALDI',30,15000),
           LocalTransfer('bus:BOM:BORIVALI','air:BOM',60,30000)] if transfers else []
    registry=LocationRegistry('SYNTHETIC_DEMO',stops,transfers=links)
    edges=(NetworkEdge('Delhi','Ahmedabad','TRAIN',100000,360),
           NetworkEdge('Ahmedabad','Mumbai','BUS',120000,420),
           NetworkEdge('Mumbai','Bengaluru','FLIGHT',300000,120))
    guard=ProviderGuard({'rail':GuardPolicy(),'bus':GuardPolicy(),'kiwi':GuardPolicy()},enabled=True)
    def rail_search(**kw):
        return [OptionPreview(Mode.TRAIN,'SYNTHETIC_RAIL','DEMO_TRAIN','NDLS','ADI',
                              at(20,6),at(20,12),100000,at(19,10),
                              availability_status='AVAILABLE',data_mode='RAIL_VALIDATED_UNVERIFIED')]
    def bus_search(**kw):
        departure=at(20,12,30) if late_bus else at(20,15)
        return [OptionPreview(Mode.BUS,'ABHIBUS_MCP','BUS1:seat:3',
                              'Ahmedabad::Paldi','Mumbai::Borivali',
                              departure,at(20,22),120000,at(19,10),
                              availability_status='UNCONFIRMED',data_mode='SEAT_QUOTE_UNVERIFIED')]
    def flight_search(**kw):
        return [OptionPreview(Mode.FLIGHT,'SYNTHETIC_FLIGHT','DEMO_FLIGHT','BOM','BLR',
                              at(21,5),at(21,7),300000,at(19,10),
                              availability_status='UNCONFIRMED')]
    config=V2Config(edges,registry,guard,flight_search=flight_search,rail_search=rail_search)
    return with_validated_bus_search(config,bus_search,{
        ('Ahmedabad','Paldi'):'bus:AMD:PALDI',
        ('Mumbai','Borivali'):'bus:BOM:BORIVALI'})
