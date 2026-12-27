import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from invoiceflow.money import parse_money, parse_percent, percent_of, format_money, MoneyError
from invoiceflow.models import Client, LineItem, Invoice, Payment, make_item

class MoneyTests(unittest.TestCase):
    def test_parse_basic(self): self.assertEqual(parse_money("123.45"), 12345)
    def test_parse_int(self): self.assertEqual(parse_money(10), 1000)
    def test_parse_thousands_comma(self): self.assertEqual(parse_money("1,234.56"), 123456)
    def test_parse_rounds_half_up(self): self.assertEqual(parse_money("0.005"), 1)
    def test_parse_zero(self): self.assertEqual(parse_money("0"), 0)
    def test_parse_negative_rejected(self):
        with self.assertRaises(MoneyError): parse_money("-5")
    def test_parse_garbage_rejected(self):
        with self.assertRaises(MoneyError): parse_money("abc")
    def test_parse_bool_rejected(self):
        with self.assertRaises(MoneyError): parse_money(True)
    def test_parse_nan_rejected(self):
        with self.assertRaises(MoneyError): parse_money("NaN")
    def test_parse_inf_rejected(self):
        with self.assertRaises(MoneyError): parse_money("Infinity")
    def test_percent_bounds(self):
        self.assertEqual(str(parse_percent("10")), "10")
        with self.assertRaises(MoneyError): parse_percent("101")
        with self.assertRaises(MoneyError): parse_percent("-1")
    def test_percent_of(self): self.assertEqual(percent_of(10000, parse_percent("10")), 1000)
    def test_percent_of_rounding(self): self.assertEqual(percent_of(999, parse_percent("10")), 100)
    def test_format(self): self.assertEqual(format_money(123456, "USD"), "USD 1,234.56")
    def test_format_negative(self): self.assertEqual(format_money(-500, "BRL"), "-BRL 5.00")
    def test_format_zero(self): self.assertEqual(format_money(0), "USD 0.00")

class ModelTests(unittest.TestCase):
    def test_client_ok(self):
        c = Client(id="CLI-0001", name="Ana", email="ana@x.example"); self.assertEqual(c.name, "Ana")
    def test_client_empty_name(self):
        with self.assertRaises(ValueError): Client(id="x", name="  ")
    def test_client_bad_email(self):
        with self.assertRaises(ValueError): Client(id="x", name="Ana", email="not-an-email")
    def test_client_long_name(self):
        with self.assertRaises(ValueError): Client(id="x", name="a" * 121)
    def test_item_total(self):
        self.assertEqual(LineItem("Work", 3, 1000).total_cents, 3000)
    def test_item_zero_qty(self):
        with self.assertRaises(ValueError): LineItem("Work", 0, 1000)
    def test_item_negative_price(self):
        with self.assertRaises(ValueError): LineItem("Work", 1, -1)
    def test_item_bool_qty(self):
        with self.assertRaises(ValueError): LineItem("Work", True, 1000)
    def test_make_item_parses_price(self):
        self.assertEqual(make_item("Work", 2, "50.00").total_cents, 10000)
    def test_payment_positive(self):
        with self.assertRaises(ValueError): Payment(amount_cents=0, paid_on="2026-01-01")
    def test_payment_bad_date(self):
        with self.assertRaises(ValueError): Payment(amount_cents=100, paid_on="01/01/2026")
    def _inv(self, **kw):
        base = dict(id="FAT-0001", number="INV-2026-0001", client_id="CLI-0001",
                    issue_date="2026-12-01", due_date="2026-12-15")
        base.update(kw); return Invoice(**base)
    def test_invoice_due_before_issue(self):
        with self.assertRaises(ValueError): self._inv(due_date="2026-11-01")
    def test_invoice_bad_status(self):
        with self.assertRaises(ValueError): self._inv(status="weird")
    def test_invoice_bad_currency(self):
        with self.assertRaises(ValueError): self._inv(currency="US")
    def test_invoice_totals_with_discount_tax(self):
        inv = self._inv(items=[LineItem("A", 2, 10000)], discount_percent="10", tax_percent="10")
        self.assertEqual(inv.subtotal_cents, 20000); self.assertEqual(inv.discount_cents, 2000)
        self.assertEqual(inv.tax_cents, 1800); self.assertEqual(inv.total_cents, 19800)
    def test_invoice_balance_after_payment(self):
        inv = self._inv(items=[LineItem("A", 1, 10000)],
                        payments=[Payment(amount_cents=4000, paid_on="2026-12-05")])
        self.assertEqual(inv.balance_cents, 6000)
    def test_invoice_roundtrip(self):
        inv = self._inv(items=[LineItem("A", 1, 500)], tax_percent="5")
        again = Invoice.from_dict(inv.to_dict())
        self.assertEqual(again.total_cents, inv.total_cents); self.assertEqual(again.items[0].description, "A")
    def test_overdue_logic(self):
        from datetime import date
        inv = self._inv(status="sent", items=[LineItem("A", 1, 500)])
        self.assertTrue(inv.is_overdue(date(2026, 12, 16)))
        self.assertFalse(inv.is_overdue(date(2026, 12, 15)))
    def test_paid_never_overdue(self):
        from datetime import date
        inv = self._inv(status="paid", items=[LineItem("A", 1, 500)],
                        payments=[Payment(amount_cents=500, paid_on="2026-12-02")])
        self.assertFalse(inv.is_overdue(date(2027, 1, 1)))

if __name__ == "__main__": unittest.main()
