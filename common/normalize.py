from __future__ import annotations

import re
from datetime import date, time

MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_MONTH = (
    r"(JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?"
    r"|SEP(?:T(?:EMBER)?)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)(?![A-Z])\.?"
)

NUMERIC_DATE = re.compile(r"(?<![\w.,/-])(\d{1,4})([/\-.])(\d{1,2})\2(\d{4}|\d{1,2})(?![\d.,]*\d)")
COMPACT_DATE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
DAY_MONTH_NAME = re.compile(rf"(?<!\d)(\d{{1,2}})(?:ST|ND|RD|TH)?[\s\-/.]*{_MONTH}[\s\-/.,]*(\d{{2,4}})(?!\d)", re.I)
MONTH_NAME_DAY = re.compile(rf"(?<![A-Z]){_MONTH}[\s\-/.]*(\d{{1,2}})(?:ST|ND|RD|TH)?[\s,\-/.]+(\d{{2,4}})(?!\d)", re.I)
TIME_COLON = re.compile(r"(?<![\d:])([01]?\d|2[0-3])\s?:\s?([0-5]\d)(?::[0-5]\d)?(?![\d:])\s*([AP]\.?M\b\.?)?", re.I)
TIME_DOT_MERIDIEM = re.compile(r"(?<![\d.])(1[0-2]|0?\d)\.([0-5]\d)\s*([AP]\.?M\b\.?)", re.I)
AMOUNT_PATTERN = re.compile(r"-?\d[\d.,]*\d|-?\d")


def clean_text(text: str | None) -> str | None:
    if text is None:
        return None
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def parse_money(text: str | None) -> float | None:
    if text is None:
        return None
    text = str(text)
    match = re.search(r"(-?)([.,]?\d[\d.,]*)", text)
    if not match:
        return None
    negative, raw = match.group(1) == "-", match.group(2).rstrip(".,")
    # "Rp.75.000", "RM.9.00": the leading dot belongs to the currency, not the number
    if raw[0] in ".," and match.start(2) > 0 and text[match.start(2) - 1].isalpha():
        raw = raw[1:]

    separators = [i for i, ch in enumerate(raw) if ch in ".,"]
    if not separators:
        value = float(raw)
    else:
        last = separators[-1]
        decimals = len(raw) - last - 1
        kinds = {raw[i] for i in separators}
        if decimals in (1, 2) and (len(kinds) == 2 or len(separators) == 1):
            value = float(re.sub(r"[.,]", "", raw[:last]) + "." + raw[last + 1:])
        else:
            value = float(re.sub(r"[.,]", "", raw))
    return -value if negative else value


def find_amounts(text: str) -> list[float]:
    amounts = []
    for match in AMOUNT_PATTERN.finditer(text):
        value = parse_money(match.group())
        if value is not None:
            amounts.append(value)
    return amounts


def _full_year(year: int) -> int:
    return year + 2000 if year < 100 else year


def _make_date(year: int, month: int, day: int) -> str | None:
    try:
        return date(_full_year(year), month, day).isoformat()
    except ValueError:
        return None


def _numeric_date(a: str, _sep: str, b: str, c: str, dayfirst: bool) -> str | None:
    if len(a) == 4:
        return _make_date(int(a), int(b), int(c))
    first, second, year = int(a), int(b), int(c)
    day, month = (first, second) if dayfirst else (second, first)
    return _make_date(year, month, day) or _make_date(year, day, month)


def find_date(text: str, dayfirst: bool = True) -> str | None:
    candidates = []
    for match in NUMERIC_DATE.finditer(text):
        parsed = _numeric_date(*match.groups(), dayfirst=dayfirst)
        if parsed:
            candidates.append((match.start(), parsed))
    for match in DAY_MONTH_NAME.finditer(text):
        day, month, year = match.groups()
        parsed = _make_date(int(year), MONTHS[month[:3].upper()], int(day))
        if parsed:
            candidates.append((match.start(), parsed))
    for match in MONTH_NAME_DAY.finditer(text):
        month, day, year = match.groups()
        parsed = _make_date(int(year), MONTHS[month[:3].upper()], int(day))
        if parsed:
            candidates.append((match.start(), parsed))
    return min(candidates)[1] if candidates else None


def parse_date(text: str | None, dayfirst: bool = True) -> str | None:
    if not text:
        return None
    compact = COMPACT_DATE.match(text.strip())
    if compact:
        return _make_date(*map(int, compact.groups()))
    return find_date(re.sub(r"\s*([/\-.])\s*", r"\1", text), dayfirst)


def find_time(text: str) -> str | None:
    matches = list(TIME_COLON.finditer(text)) + list(TIME_DOT_MERIDIEM.finditer(text))
    for match in sorted(matches, key=lambda m: m.start()):
        hour, minute, meridiem = int(match.group(1)), int(match.group(2)), match.group(3)
        if meridiem:
            if hour > 12:
                continue
            is_pm = meridiem.upper().startswith("P")
            hour = hour % 12 + (12 if is_pm else 0)
        return time(hour, minute).strftime("%H:%M")
    return None


def parse_time(text: str | None) -> str | None:
    return find_time(text) if text else None


def parse_quantity(text: str | None) -> float | None:
    if text is None:
        return None
    match = re.search(r"\d+(?:[.,]\d+)?", str(text))
    if not match:
        return None
    value = float(match.group().replace(",", "."))
    return value if value > 0 else None
