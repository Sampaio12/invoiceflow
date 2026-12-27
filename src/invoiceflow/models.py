"""Data models with strict validation. All amounts are integer cents."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from datetime import date

from .money import parse_money, MoneyError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STATUSES = ("draft", "sent", "paid", "overdue", "cancelled", "partially_paid")


def _require_text(value, field_name, max_len=200):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(f"{field_name} is too long (max {max_len})")
    return value


def parse_date(value, field_name="date") -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"{field_name} must be an ISO date (YYYY-MM-DD), got {value!r}")


@dataclass
class Client:
    id: str
    name: str
    email: str = ""
    company: str = ""
    phone: str = ""
    address: str = ""
    tax_id: str = ""
    notes: str = ""
    created_at: str = ""

    def __post_init__(self):
        self.name = _require_text(self.name, "client name", 120)
        if self.email:
            if not EMAIL_RE.match(self.email):
                raise ValueError(f"invalid email: {self.email!r}")
        for f in ("company", "phone", "address", "tax_id", "notes"):
            v = getattr(self, f)
            if not isinstance(v, str):
                raise ValueError(f"{f} must be a string")
            if len(v) > 500:
                raise ValueError(f"{f} is too long (max 500)")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class LineItem:
    description: str
    quantity: int = 1
    unit_price_cents: int = 0

    def __post_init__(self):
        self.description = _require_text(self.description, "item description", 300)
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int):
            raise ValueError("quantity must be an integer")
        if self.quantity < 1 or self.quantity > 100000:
            raise ValueError("quantity must be between 1 and 100000")
        if isinstance(self.unit_price_cents, bool) or not isinstance(self.unit_price_cents, int):
            raise ValueError("unit price must be integer cents")
        if self.unit_price_cents < 0:
            raise ValueError("unit price cannot be negative")

    @property
    def total_cents(self) -> int:
        return self.quantity * self.unit_price_cents

    def to_dict(self):
        return {"description": self.description, "quantity": self.quantity,
                "unit_price_cents": self.unit_price_cents, "total_cents": self.total_cents}

    @classmethod
    def from_dict(cls, d):
        return cls(description=d["description"], quantity=int(d["quantity"]),
                   unit_price_cents=int(d["unit_price_cents"]))


@dataclass
class Payment:
    amount_cents: int
    paid_on: str
    method: str = "bank_transfer"
    reference: str = ""

    def __post_init__(self):
        if isinstance(self.amount_cents, bool) or not isinstance(self.amount_cents, int) or self.amount_cents <= 0:
            raise ValueError("payment amount must be positive integer cents")
        parse_date(self.paid_on, "paid_on")
        self.method = _require_text(self.method, "payment method", 40)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(amount_cents=int(d["amount_cents"]), paid_on=d["paid_on"],
                   method=d.get("method", "bank_transfer"), reference=d.get("reference", ""))


@dataclass
class Invoice:
    id: str
    number: str
    client_id: str
    issue_date: str
    due_date: str
    items: list = field(default_factory=list)
    status: str = "draft"
    discount_percent: str = "0"
    tax_percent: str = "0"
    currency: str = "USD"
    notes: str = ""
    payments: list = field(default_factory=list)
    created_at: str = ""
    sent_at: str = ""
    paid_at: str = ""

    def __post_init__(self):
        _require_text(self.number, "invoice number", 40)
        _require_text(self.client_id, "client_id", 60)
        parse_date(self.issue_date, "issue_date")
        parse_date(self.due_date, "due_date")
        if parse_date(self.due_date) < parse_date(self.issue_date):
            raise ValueError("due_date cannot be before issue_date")
        if self.status not in STATUSES:
            raise ValueError(f"invalid status: {self.status!r}")
        if not re.fullmatch(r"[A-Z]{3}", self.currency or ""):
            raise ValueError("currency must be a 3-letter code like USD or BRL")
        self.items = [i if isinstance(i, LineItem) else LineItem.from_dict(i) for i in self.items]
        self.payments = [p if isinstance(p, Payment) else Payment.from_dict(p) for p in self.payments]

    # ---- totals ---------------------------------------------------------
    @property
    def subtotal_cents(self) -> int:
        return sum(i.total_cents for i in self.items)

    @property
    def discount_cents(self) -> int:
        from .money import percent_of, parse_percent
        return percent_of(self.subtotal_cents, parse_percent(self.discount_percent))

    @property
    def taxable_cents(self) -> int:
        return self.subtotal_cents - self.discount_cents

    @property
    def tax_cents(self) -> int:
        from .money import percent_of, parse_percent
        return percent_of(self.taxable_cents, parse_percent(self.tax_percent))

    @property
    def total_cents(self) -> int:
        return self.taxable_cents + self.tax_cents

    @property
    def paid_cents(self) -> int:
        return sum(p.amount_cents for p in self.payments)

    @property
    def balance_cents(self) -> int:
        return self.total_cents - self.paid_cents

    def is_overdue(self, today=None) -> bool:
        if self.status in ("paid", "cancelled", "draft"):
            return False
        today = today or date.today()
        return parse_date(self.due_date) < today and self.balance_cents > 0

    def effective_status(self, today=None) -> str:
        if self.is_overdue(today):
            return "overdue"
        return self.status

    def to_dict(self):
        d = asdict(self)
        d["items"] = [i.to_dict() for i in self.items]
        d["payments"] = [p.to_dict() for p in self.payments]
        d.update(subtotal_cents=self.subtotal_cents, discount_cents=self.discount_cents,
                 tax_cents=self.tax_cents, total_cents=self.total_cents,
                 paid_cents=self.paid_cents, balance_cents=self.balance_cents)
        return d

    @classmethod
    def from_dict(cls, d):
        known = {f for f in cls.__dataclass_fields__}
        clean = {k: v for k, v in d.items() if k in known}
        clean["items"] = [LineItem.from_dict(i) for i in d.get("items", [])]
        clean["payments"] = [Payment.from_dict(p) for p in d.get("payments", [])]
        return cls(**clean)


def make_item(description, quantity, unit_price) -> LineItem:
    """Build a LineItem from user-facing values (unit_price like '120.00')."""
    try:
        cents = parse_money(unit_price)
    except MoneyError as e:
        raise ValueError(str(e))
    return LineItem(description=description, quantity=quantity, unit_price_cents=cents)
