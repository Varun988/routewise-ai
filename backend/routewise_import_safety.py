"""Offline safety checks for external research archive imports."""
import zipfile


def validate_gtfs_archive(z, *, max_total_uncompressed=250_000_000,
                          max_member_uncompressed=100_000_000, max_members=100):
    if not isinstance(z, zipfile.ZipFile):
        raise ValueError('ZIP archive required')
    members = z.infolist()
    if len(members) > max_members:
        raise ValueError('Too many GTFS archive members')
    total = 0
    names = set()
    for entry in members:
        name = entry.filename
        if name in names:
            raise ValueError('Duplicate GTFS member')
        names.add(name)
        if name.startswith('/') or chr(92) in name or '..' in name.split('/'):
            raise ValueError('Unsafe GTFS archive path')
        if entry.is_dir():
            continue
        if entry.file_size > max_member_uncompressed:
            raise ValueError('Oversized GTFS member')
        total += entry.file_size
        if total > max_total_uncompressed:
            raise ValueError('GTFS archive exceeds total uncompressed limit')
    for required in ('stops.txt', 'routes.txt', 'trips.txt', 'stop_times.txt'):
        if required not in names:
            raise ValueError('Missing GTFS member: ' + required)
    return total
