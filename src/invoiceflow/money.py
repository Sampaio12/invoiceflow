"""Money handling: everything is stored as integer cents; parsing uses Decimal
so binary float rounding can never corrupt an amount."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class MoneyError(ValueError):
    pass


import re

_MONEY_RE = re.compile(r"^(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


def parse_money(value) -> int:
    """Parse '123.45', 123.45 or 123 into integer cents. Rejects junk/negatives,
    scientific notation and underscore separators."""
    if isinstance(value, bool):
        raise MoneyError("boolean is not a money amount")
    if isinstance(value, str) and not _MONEY_RE.match(value.strip()):
        raise MoneyError(f"invalid money amount: {value!r}")
    try:
        d = Decimal(str(value).strip().replace(",", "")) if isinstance(value, str) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise MoneyError(f"invalid money amount: {value!r}")
    if not d.is_finite():
        raise MoneyError("money amount must be finite")
    if d < 0:
        raise MoneyError("money amount cannot be negative")
    cents = (d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(cents)


def parse_percent(value) -> Decimal:
    """Parse a percentage in [0, 100] as Decimal."""
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise MoneyError(f"invalid percent: {value!r}")
    if not d.is_finite() or d < 0 or d > 100:
        raise MoneyError("percent must be between 0 and 100")
    return d


def percent_of(cents: int, pct: Decimal) -> int:
    return int((Decimal(cents) * pct / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_money(cents: int, currency: str = "USD") -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    return f"{sign}{currency} {cents // 100:,}.{cents % 100:02d}"
