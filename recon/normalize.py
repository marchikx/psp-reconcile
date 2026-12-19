"""Turn messy provider values into comparable ones: amounts in cents, ISO dates, one status vocabulary."""
from __future__ import annotations

import re
from functools import lru_cache
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

STATUS = {
    "paid": {"paid", "succeeded", "success", "successful", "completed", "complete", "approved", "settled", "captured", "ok"},
    "failed": {"failed", "declined", "error", "rejected", "cancelled", "canceled", "expired"},
    "refunded": {"refunded", "refund", "reversed", "chargeback", "charged_back"},
    "pending": {"pending", "processing", "in_progress", "new", "created", "authorized"},
}
_STATUS_LOOKUP = {alias: canon for canon, aliases in STATUS.items() for alias in aliases}

_NOT_NUMBER = re.compile(r"[^\d,.\-]")
_PLAIN = re.compile(r"(-?)(\d+)(?:\.(\d{1,2}))?$")

DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%Y%m%d")


class ValueProblem(ValueError):
    """A cell that cannot be read; the row goes to the 'unreadable' bucket instead of being guessed."""


def amount_cents(raw: str) -> int:
    """'1 234,50' / '1,234.50' / '1234.5' / '-12' / '€ 9,99' -> cents as int. Never uses float."""
    s = (raw or "").strip().replace("\u00a0", " ")
    s = _NOT_NUMBER.sub("", s)  # drop currency signs and spaces
    if not re.search(r"\d", s):
        raise ValueProblem(f"no digits in amount {raw!r}")
    last_comma, last_dot = s.rfind(","), s.rfind(".")
    if last_comma > last_dot:  # comma is the decimal separator: 1.234,50
        s = s.replace(".", "").replace(",", ".")
    else:  # dot is the decimal separator (or none): 1,234.50
        s = s.replace(",", "")
    m = _PLAIN.match(s)
    if m:  # fast path for the common '1234.5' shape: integer arithmetic, no Decimal
        whole, frac = m.group(2), (m.group(3) or "").ljust(2, "0")
        cents = int(whole) * 100 + int(frac)
        return -cents if m.group(1) else cents
    try:
        value = Decimal(s)
    except InvalidOperation as e:
        raise ValueProblem(f"bad amount {raw!r}") from e
    cents = value * 100
    if cents != cents.to_integral_value():
        raise ValueProblem(f"more than 2 decimals in {raw!r}")
    return int(cents)


def iso_date(raw: str) -> str:
    return _iso_date((raw or "").strip())


@lru_cache(maxsize=65536)  # exports repeat the same few dates; strptime is the slow part
def _iso_date(s: str) -> str:
    s = s.split("T")[0].split(" ")[0]  # drop time part
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueProblem(f"unknown date format {s!r}")


@lru_cache(maxsize=1024)
def status(raw: str) -> str:
    key = re.sub(r"[\s\-]+", "_", (raw or "").strip().lower())
    if key not in _STATUS_LOOKUP:
        raise ValueProblem(f"unknown status {raw!r}")
    return _STATUS_LOOKUP[key]


def ref(raw: str) -> str:
    """Provider references arrive with spaces, quotes and mixed case."""
    return re.sub(r"\s+", "", (raw or "").strip().strip("'\"")).upper()


def currency(raw: str) -> str:
    return (raw or "").strip().upper()


def days_between(a: str, b: str) -> int:
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
