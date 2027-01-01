"""Parse untrusted AbhiBus MCP Markdown. Results are NOT verified or bookable."""
from dataclasses import dataclass
from decimal import Decimal
import re

class MarkdownParseError(ValueError):
    pass

@dataclass(frozen=True)
class BusOption:
    number: int
    departure: str
    arrival: str
    operator: str
    advertised_fare_paise: int
    bus_ref: str  # opaque: never log or return through public API

@dataclass(frozen=True)
class Seat:
    seat_id: str
    fare_paise: int

@dataclass(frozen=True)
class Point:
    number: int
    label: str
    time: str
    address: str

@dataclass(frozen=True)
class Layout:
    seats: tuple[Seat, ...]
    boarding: tuple[Point, ...]
    dropping: tuple[Point, ...]

MONEY = re.compile(r'₹([\d,]+(?:\.\d{1,2})?)')
TIMES = re.compile(r'\b\d{1,2}:\d{2}\s*[AP]M\b', re.I)
REF = re.compile(r'^- option (\d+) busRef: (\S+)$', re.I)
POINT = re.compile(r'^(\d+)\. (.+?) (\d{1,2}:\d{2} [AP]M) \((.+)\)$', re.I)
SEAT_ROW = re.compile(r'^\| \*\*(₹[\d,]+(?:\.\d{1,2})?)\*\* \| ([^|]+)\|')

def money(text):
    match = MONEY.search(text)
    if not match:
        raise MarkdownParseError('Missing INR fare')
    amount = Decimal(match.group(1).replace(',', '')) * 100
    if amount <= 0 or amount != amount.to_integral_value():
        raise MarkdownParseError('Invalid INR fare')
    return int(amount)

def parse_search(text, max_options=10):
    if not isinstance(text, str) or len(text) > 250000 or not 1 <= max_options <= 50:
        raise MarkdownParseError('Invalid response or limit')
    public = text.split('[assistant notes:', 1)[0]
    rows = {}
    for line in public.splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 4 or not cells[0].isdigit():
            continue
        number = int(cells[0])
        times = TIMES.findall(cells[1])
        if number in rows or len(times) != 2:
            raise MarkdownParseError('Duplicate option or invalid times')
        rows[number] = (times[0], times[1], cells[2].replace('**', ''), money(cells[3]))
    refs = {}
    for line in text.splitlines():
        match = REF.fullmatch(line.strip())
        if match:
            number, ref = int(match.group(1)), match.group(2)
            if number in refs or ref == '[REDACTED]' or len(ref) > 512:
                raise MarkdownParseError('Invalid reference')
            refs[number] = ref
    if not rows or len(rows) > max_options or set(rows) != set(refs):
        raise MarkdownParseError('Search rows and references mismatch')
    return tuple(BusOption(n, *rows[n], refs[n]) for n in sorted(rows))

def parse_layout(text, max_seats=200):
    if not isinstance(text, str) or len(text) > 250000 or not 1 <= max_seats <= 500:
        raise MarkdownParseError('Invalid layout')
    seats = {}
    for line in text.splitlines():
        match = SEAT_ROW.match(line.strip())
        if match:
            fare = money(match.group(1))
            for seat in match.group(2).split(','):
                seat = seat.strip()
                if not re.fullmatch(r'[A-Za-z]{1,4}\d{1,3}', seat) or seat in seats:
                    raise MarkdownParseError('Invalid or duplicate seat')
                seats[seat] = fare
    if not seats or len(seats) > max_seats:
        raise MarkdownParseError('Detailed seat fare table required')
    points = {'boarding': [], 'dropping': []}
    section = None
    for line in text.splitlines():
        line = line.strip()
        if re.fullmatch(r'Boarding points \(\d+\):', line, re.I):
            section = 'boarding'
        elif re.fullmatch(r'Dropping points \(\d+\):', line, re.I):
            section = 'dropping'
        elif section:
            match = POINT.fullmatch(line)
            if match:
                points[section].append(Point(int(match.group(1)), match.group(2), match.group(3), match.group(4)))
            elif line:
                section = None
    if not points['boarding'] or not points['dropping']:
        raise MarkdownParseError('Exact boarding and dropping points required')
    for group in points.values():
        if len(group) > 100 or len({p.number for p in group}) != len(group):
            raise MarkdownParseError('Invalid point inventory')
    return Layout(tuple(Seat(k, v) for k, v in sorted(seats.items(), key=lambda x: (x[1], x[0]))), tuple(points['boarding']), tuple(points['dropping']))

def resolve_exact(city, point, reviewed):
    """Reviewed mapping keys must be (city, exact label, exact address)."""
    stop_id = reviewed.get((city, point.label, point.address))
    if not stop_id:
        raise MarkdownParseError('UNMAPPED_PROVIDER_POINT')
    return stop_id
