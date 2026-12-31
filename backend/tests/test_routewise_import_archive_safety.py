"""Offline archive validation tests; no downloads or provider calls."""
import io
import zipfile
import pytest
from routewise_import_safety import validate_gtfs_archive


def archive(items):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for name, content in items:
            z.writestr(name, content)
    out.seek(0)
    return zipfile.ZipFile(out)


def base():
    return [(name, 'a,b\n1,2\n') for name in
            ('stops.txt','routes.txt','trips.txt','stop_times.txt')]


def test_valid_archive():
    with archive(base()) as z:
        assert validate_gtfs_archive(z) > 0


def test_total_uncompressed_limit():
    with archive(base()) as z:
        with pytest.raises(ValueError, match='total uncompressed'):
            validate_gtfs_archive(z, max_total_uncompressed=4)


def test_missing_member():
    with archive(base()[:-1]) as z:
        with pytest.raises(ValueError, match='Missing GTFS'):
            validate_gtfs_archive(z)


def test_unsafe_path():
    with archive(base() + [('../bad.txt','x')]) as z:
        with pytest.raises(ValueError, match='Unsafe'):
            validate_gtfs_archive(z)


def test_duplicate_member():
    with archive(base() + [('stops.txt','duplicate')]) as z:
        with pytest.raises(ValueError, match='Duplicate'):
            validate_gtfs_archive(z)
