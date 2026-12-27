"""Business logic: clients, invoices, lifecycle, payments, search."""

from __future__ import annotations

from datetime import date, timedelta

from .models import Client, Invoice, LineItem, Payment, make_item, parse_date
from .money import parse_money, parse_percent, MoneyError
from .storage import JsonStore, StoreError

__all__ = ["InvoiceService", "InvoiceFlowError", "StoreError"]


class InvoiceFlowError(Exception):
    pass


class InvoiceService:
    def __init__(self, store_path: str, config: dict | None = None):
        self.store = JsonStore(store_path)
        self.config = {
            "business_name": "My Business",
            "currency": "USD",
            "default_tax_percent": "0",
            "default_due_days": 14,
            "invoice_prefix": "INV",
        }
        if config:
            self.config.update(config)
        self.data = self.store.load()

    # ---- persistence ----------------------------------------------------
    def _save(self):
        self.store.save(self.data)

    def _next_id(self, kind: str, prefix: str) -> str:
        self.data["counters"][kind] += 1
        return f"{prefix}-{self.data['counters'][kind]:04d}"

    # ---- clients ----------------------------------------------------------
    def add_client(self, name, email="", company="", phone="", address="", tax_id="", notes="") -> Client:
        try:
            client = Client(id="", name=name, email=email, company=company, phone=phone,
                            address=address, tax_id=tax_id, notes=notes,
                            created_at=date.today().isoformat())
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        client.id = self._next_id("client", "CLI")
        self.data["clients"].append(client.to_dict())
        self._save()
        return client

    def get_client(self, client_id: str) -> Client:
        for c in self.data["clients"]:
            if c["id"] == client_id:
                return Client.from_dict(c)
        raise InvoiceFlowError(f"client not found: {client_id}")

    def list_clients(self, query: str = "") -> list:
        clients = [Client.from_dict(c) for c in self.data["clients"]]
        if query:
            q = query.lower()
            clients = [c for c in clients if q in c.name.lower() or q in c.company.lower()
                       or q in c.email.lower()]
        return sorted(clients, key=lambda c: c.name.lower())

    def update_client(self, client_id: str, **fields) -> Client:
        client = self.get_client(client_id)
        allowed = {"name", "email", "company", "phone", "address", "tax_id", "notes"}
        unknown = set(fields) - allowed
        if unknown:
            raise InvoiceFlowError(f"unknown client fields: {sorted(unknown)}")
        for k, v in fields.items():
            setattr(client, k, v)
        try:
            Client(**client.to_dict())  # re-validate the merged record
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        for i, c in enumerate(self.data["clients"]):
            if c["id"] == client_id:
                self.data["clients"][i] = client.to_dict()
        self._save()
        return client

    def remove_client(self, client_id: str) -> None:
        self.get_client(client_id)
        if any(inv["client_id"] == client_id for inv in self.data["invoices"]):
            raise InvoiceFlowError("client has invoices and cannot be removed (audit trail)")
        self.data["clients"] = [c for c in self.data["clients"] if c["id"] != client_id]
        self._save()

    # ---- invoices ---------------------------------------------------------
    def create_invoice(self, client_id, issue_date=None, due_days=None, due_date=None,
                       discount_percent="0", tax_percent=None, currency=None, notes="") -> Invoice:
        self.get_client(client_id)  # must exist
        try:
            issue = parse_date(issue_date) if issue_date else date.today()
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        if due_date:
            try:
                due = parse_date(due_date)
            except ValueError as e:
                raise InvoiceFlowError(str(e))
        else:
            days = self.config["default_due_days"] if due_days is None else due_days
            if isinstance(days, bool) or not isinstance(days, int) or days < 0 or days > 3650:
                raise InvoiceFlowError("due_days must be an integer between 0 and 3650")
            due = issue + timedelta(days=days)
        try:
            parse_percent(discount_percent)
            tax = self.config["default_tax_percent"] if tax_percent is None else tax_percent
            parse_percent(tax)
        except MoneyError as e:
            raise InvoiceFlowError(str(e))
        number = self._next_invoice_number(issue.year)
        try:
            inv = Invoice(id=self._next_id("invoice", "FAT"), number=number, client_id=client_id,
                          issue_date=issue.isoformat(), due_date=due.isoformat(),
                          discount_percent=str(discount_percent), tax_percent=str(tax),
                          currency=currency or self.config["currency"], notes=notes,
                          created_at=date.today().isoformat())
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        self.data["invoices"].append(inv.to_dict())
        self._save()
        return inv

    def _next_invoice_number(self, year: int) -> str:
        """Sequence is per issue year, so a backdated invoice is numbered in its own year."""
        seq = sum(1 for inv in self.data["invoices"]
                  if inv["number"].startswith(f"{self.config['invoice_prefix']}-{year}-")) + 1
        return f"{self.config['invoice_prefix']}-{year}-{seq:04d}"

    def get_invoice(self, invoice_id_or_number: str) -> Invoice:
        for inv in self.data["invoices"]:
            if inv["id"] == invoice_id_or_number or inv["number"] == invoice_id_or_number:
                return Invoice.from_dict(inv)
        raise InvoiceFlowError(f"invoice not found: {invoice_id_or_number}")

    def _replace_invoice(self, invoice: Invoice) -> None:
        for i, inv in enumerate(self.data["invoices"]):
            if inv["id"] == invoice.id:
                self.data["invoices"][i] = invoice.to_dict()
                self._save()
                return
        raise InvoiceFlowError(f"invoice not found: {invoice.id}")

    def add_item(self, invoice_ref, description, quantity=1, unit_price="0") -> Invoice:
        inv = self.get_invoice(invoice_ref)
        if inv.status != "draft":
            raise InvoiceFlowError("items can only be changed while the invoice is a draft")
        try:
            item = make_item(description, quantity, unit_price)
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        inv.items.append(item)
        self._replace_invoice(inv)
        return inv

    def remove_item(self, invoice_ref, index: int) -> Invoice:
        inv = self.get_invoice(invoice_ref)
        if inv.status != "draft":
            raise InvoiceFlowError("items can only be changed while the invoice is a draft")
        if not isinstance(index, int) or index < 1 or index > len(inv.items):
            raise InvoiceFlowError(f"item index out of range: {index}")
        inv.items.pop(index - 1)
        self._replace_invoice(inv)
        return inv

    def send_invoice(self, invoice_ref) -> Invoice:
        inv = self.get_invoice(invoice_ref)
        if inv.status != "draft":
            raise InvoiceFlowError(f"only a draft can be sent (current: {inv.status})")
        if not inv.items:
            raise InvoiceFlowError("cannot send an invoice with no items")
        if inv.total_cents <= 0:
            raise InvoiceFlowError("cannot send an invoice with a zero total")
        inv.status = "sent"
        inv.sent_at = date.today().isoformat()
        self._replace_invoice(inv)
        return inv

    def record_payment(self, invoice_ref, amount, paid_on=None, method="bank_transfer", reference="") -> Invoice:
        inv = self.get_invoice(invoice_ref)
        if inv.status in ("draft", "cancelled", "paid"):
            raise InvoiceFlowError(f"cannot record a payment on a {inv.status} invoice")
        try:
            cents = parse_money(amount)
        except MoneyError as e:
            raise InvoiceFlowError(str(e))
        if cents <= 0:
            raise InvoiceFlowError("payment amount must be positive")
        if cents > inv.balance_cents:
            raise InvoiceFlowError(
                f"payment exceeds the open balance ({inv.balance_cents} cents)")
        try:
            paid_day = parse_date(paid_on) if paid_on else date.today()
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        if paid_day < parse_date(inv.issue_date):
            raise InvoiceFlowError("payment date cannot be before the invoice issue date")
        if paid_day > date.today():
            raise InvoiceFlowError("payment date cannot be in the future")
        try:
            payment = Payment(amount_cents=cents, paid_on=paid_day.isoformat(),
                              method=method, reference=reference)
        except ValueError as e:
            raise InvoiceFlowError(str(e))
        inv.payments.append(payment)
        if inv.balance_cents == 0:
            inv.status = "paid"
            inv.paid_at = payment.paid_on
        else:
            inv.status = "partially_paid"
        self._replace_invoice(inv)
        return inv

    def cancel_invoice(self, invoice_ref) -> Invoice:
        inv = self.get_invoice(invoice_ref)
        if inv.status == "paid":
            raise InvoiceFlowError("a paid invoice cannot be cancelled")
        if inv.status == "cancelled":
            raise InvoiceFlowError("invoice is already cancelled")
        if inv.payments:
            raise InvoiceFlowError("an invoice with payments cannot be cancelled")
        inv.status = "cancelled"
        self._replace_invoice(inv)
        return inv

    def refresh_statuses(self, today=None) -> int:
        """Mark sent/partially_paid invoices past due as overdue. Returns count changed."""
        today = today or date.today()
        changed = 0
        for raw in self.data["invoices"]:
            inv = Invoice.from_dict(raw)
            if inv.status in ("sent", "partially_paid") and inv.is_overdue(today):
                raw["status"] = "overdue"
                changed += 1
        if changed:
            self._save()
        return changed

    def list_invoices(self, status=None, client_id=None, query="", today=None) -> list:
        out = []
        for raw in self.data["invoices"]:
            inv = Invoice.from_dict(raw)
            if status and inv.effective_status(today) != status:
                continue
            if client_id and inv.client_id != client_id:
                continue
            if query:
                client = self.get_client(inv.client_id)
                hay = f"{inv.number} {client.name} {client.company}".lower()
                if query.lower() not in hay:
                    continue
            out.append(inv)
        return sorted(out, key=lambda i: (i.issue_date, i.number))
