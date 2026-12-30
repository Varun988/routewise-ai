"""Safe structural inspection of railway JSON; no response values emitted."""
import re

SAFE_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,44}$")


def schema_paths(payload, *, max_paths=100, max_depth=6):
    """Return (path, type) pairs, with no leaf values or dictionary values.

    Keys can themselves contain sensitive information, so only allowlisted
    structural-looking keys are emitted. Arrays are represented by [*].
    """
    if type(max_paths) is not int or not 1 <= max_paths <= 1000:
        raise ValueError('Invalid max_paths')
    if type(max_depth) is not int or not 0 <= max_depth <= 12:
        raise ValueError('Invalid max_depth')
    result = []
    seen = set()

    def visit(value, path, depth):
        if len(result) >= max_paths or path in seen:
            return
        seen.add(path)
        if isinstance(value, dict):
            kind = 'object'
        elif isinstance(value, list):
            kind = 'array'
        elif value is None:
            kind = 'null'
        elif isinstance(value, bool):
            kind = 'boolean'
        elif isinstance(value, (int, float)):
            kind = 'number'
        elif isinstance(value, str):
            kind = 'string'
        else:
            kind = 'unsupported'
        result.append((path, kind))
        if depth >= max_depth:
            return
        if isinstance(value, dict):
            for key, child in value.items():
                if len(result) >= max_paths:
                    break
                if isinstance(key, str) and SAFE_KEY.fullmatch(key):
                    visit(child, path + '.' + key, depth + 1)
                else:
                    visit(None, path + '.<redacted-key>', depth + 1)
        elif isinstance(value, list):
            # Examine at most 3 items, without exposing values.
            for child in value[:3]:
                visit(child, path + '[*]', depth + 1)

    visit(payload, '$', 0)
    return result


def print_schema(payload, *, max_paths=100, max_depth=6):
    for path, kind in schema_paths(payload, max_paths=max_paths, max_depth=max_depth):
        print(path, kind)
