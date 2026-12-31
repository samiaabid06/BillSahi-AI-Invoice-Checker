"""Turn the text on an invoice into dates, amounts and GSTINs."""
import re
from datetime import date, datetime

GSTIN_PATTERN = re.compile(r"^(?:[0-3][0-9]|97|99)[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_TO_DIGIT = str.maketrans("OQDILSBZG", "000115826")
_TO_LETTER = str.maketrans("01582", "OISBZ")
_LOOKALIKE = {"O": "0", "0": "O", "I": "1", "1": "I", "S": "5", "5": "S", "B": "8", "8": "B", "Z": "2", "2": "Z"}
_MONTHS = {m: i for i, m in enumerate(("jan feb mar apr may jun jul aug sep oct nov dec").split(), 1)}


def gstin_check_char(first14: str) -> str:
    """The last GSTIN character is calculated from the first 14."""
    total = 0
    for i, char in enumerate(first14):
        product = _CHARS.index(char) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return _CHARS[(36 - total % 36) % 36]


def gstin_problem(value: str) -> str | None:
    if len(value) != 15:
        return f"has {len(value)} characters, but a GSTIN has 15"
    if not GSTIN_PATTERN.match(value):
        return "does not follow the GSTIN pattern"
    if gstin_check_char(value[:14]) != value[14]:
        return "has a wrong check character, so one of its characters is probably wrong"
    return None


def clean_gstin(text: str) -> str | None:
    """Remove spaces and fix letter/number mix-ups that OCR often makes, using the fixed pattern."""
    raw = re.sub(r"[^A-Z0-9]", "", text.upper())
    if len(raw) != 15:
        return raw or None
    if not gstin_problem(raw):
        return raw
    fixed = (raw[:2].translate(_TO_DIGIT) + raw[2:7].translate(_TO_LETTER) + raw[7:11].translate(_TO_DIGIT)
             + raw[11].translate(_TO_LETTER) + raw[12] + "Z" + raw[14])
    # Keep a repair only when the check character proves it.
    for candidate in (fixed, *(fixed[:14] + c for c in _LOOKALIKE.get(raw[14], ""))):
        if not gstin_problem(candidate):
            return candidate
    return raw


def parse_amount(text: str | None) -> int | None:
    """'₹1,84,000.50' -> 18400050 paise. Returns None when the text is not one clear amount."""
    if text is None:
        return None
    cleaned = re.sub(r"(?i)(rs\.?|inr|₹|/-|\s)", "", str(text)).strip(":=*|")
    if len(cleaned)>40:
        return None
    negative = cleaned.startswith("-") or (cleaned.startswith("(") and cleaned.endswith(")"))
    cleaned = cleaned.strip("()-+")
    if re.fullmatch(r"\d{1,3}([.,]\d{2,3})*[.,]\d{3}[.,]\d{2}", cleaned) or re.fullmatch(r"\d[\d,]*\.\d{1,2}", cleaned):
        digits = re.sub(r"[.,]", "", cleaned[:-3] if cleaned[-3] in ".," else cleaned.rsplit(".", 1)[0])
        tail = re.split(r"[.,]", cleaned)[-1].ljust(2, "0")
        paise = int(digits or 0) * 100 + int(tail)
    elif re.fullmatch(r"\d[\d,]*", cleaned):
        paise = int(cleaned.replace(",", "")) * 100
    else:
        return None
    if paise > 10**13:
        return None
    return -paise if negative else paise


def format_amount(paise: int | None) -> str | None:
    """18400050 -> '1,84,000.50' with Indian digit groups."""
    if paise is None:
        return None
    whole, part = divmod(abs(paise), 100)
    text = str(whole)
    if len(text) > 3:
        head, tail = text[:-3], text[-3:]
        text = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1] + [tail])
    return f"{'-' if paise < 0 else ''}{text}.{part:02d}"


def parse_date(text: str | None) -> date | None:
    """Reads Indian day-first dates: 10/12/2026, 10-Dec-26, 10 December 2026, and 2026-12-10."""
    if not text:
        return None
    text = text.strip()
    match = re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if match:
        year, month, day = map(int, match.groups())
        return _date(year, month, day)
    match = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]*([A-Za-z]{3,9})[\s\-/.,']*(\d{4}|\d{2})\b", text)
    if match and match[2][:3].lower() in _MONTHS:
        return _date(int(match[3]), _MONTHS[match[2][:3].lower()], int(match[1]))
    match = re.search(r"\b([A-Za-z]{3,9})\s*(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})\b", text)
    if match and match[1][:3].lower() in _MONTHS:
        return _date(int(match[3]), _MONTHS[match[1][:3].lower()], int(match[2]))
    match = re.search(r"\b(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4}|\d{2})\b", text)
    if match:
        day, month, year = map(int, match.groups())
        return _date(year, month, day)
    return None


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return datetime(year + 2000 if year < 100 else year, month, day).date()
    except ValueError:
        return None


def number_key(value: str | None) -> str | None:
    """Two invoice numbers with the same key look the same after common OCR mix-ups (O/0, I/1)."""
    if not value:
        return None
    key = re.sub(r"[^A-Z0-9]", "", value.upper()).translate(str.maketrans("OIL", "011"))
    return key or None


def name_key(value: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", value.lower()).split()
    return " ".join(w for w in words if w not in {"pvt", "private", "ltd", "limited", "llp", "the", "m", "s", "ms"})
