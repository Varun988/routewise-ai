"""Safe, bounded diagnostics for railway search candidates. No provider calls."""
from collections import Counter
from dataclasses import dataclass

@dataclass(frozen=True)
class RailCandidateAudit:
    selected: tuple[str, ...]
    reasons: tuple[tuple[str, int], ...]
    total_rows: int


def audit_search_candidates(rows, *, origin, destination, max_candidates=3):
    if not isinstance(rows, list) or not isinstance(origin, str) or not isinstance(destination, str):
        raise ValueError('Invalid search response input')
    if type(max_candidates) is not int or not 1 <= max_candidates <= 10:
        raise ValueError('Invalid candidate cap')
    counts=Counter()
    selected=[]
    for row in rows:
        if not isinstance(row, dict):
            counts['NON_OBJECT_ROW']+=1
            continue
        number=row.get('trainNo')
        if not (isinstance(number, str) and len(number)==5 and number.isascii() and number.isdigit()):
            counts['INVALID_TRAIN_NUMBER']+=1
        elif row.get('fromStation')!=origin or row.get('toStation')!=destination:
            counts['ENDPOINT_MISMATCH']+=1
        elif number in selected:
            counts['DUPLICATE']+=1
        elif len(selected)>=max_candidates:
            counts['CANDIDATE_CAP']+=1
        else:
            selected.append(number)
            counts['SELECTED']+=1
    return RailCandidateAudit(tuple(selected), tuple(sorted(counts.items())), len(rows))
