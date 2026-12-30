import re
from .models import Availability

def normalize_status(value):
    text = str(value or '').strip().upper()
    if not text or text.startswith(('NOT AVAILABLE', 'UNAVAILABLE', 'NO SEATS')):
        return Availability.UNKNOWN
    if re.search(r'(?:GNWL|RLWL|PQWL|TQWL|CKWL|WL)\s*[/#:-]?\s*\d+', text) or re.search(r'\b(?:WL|WAITLIST|WAITING LIST)\b', text):
        return Availability.WAITLIST
    if re.search(r'RAC\s*[/#:-]?\s*\d+', text) or re.search(r'\bRAC\b', text):
        return Availability.RAC
    if re.search(r'\b(?:CNF|CONFIRMED|AVAILABLE|AVL)\b', text) or re.search(r'(?:AVL|AVAILABLE)\s*[-/:]?\s*\d+', text):
        return Availability.CONFIRMED
    return Availability.UNKNOWN
