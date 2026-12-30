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
