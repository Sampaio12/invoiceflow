"""Regression tests for the independent audit of 2026-12-27 (findings D1, D4-D7)."""
import sys, os, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from invoiceflow.money import parse_money, MoneyError
from invoiceflow.service import InvoiceService, InvoiceFlowError
from invoiceflow.exporters import ledger_to_csv

class AuditRegressionTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "a.json")
        self.svc = InvoiceService(self.db, {})
        self.ana = self.svc.add_client("Ana")
    def test_D1_backdated_invoice_numbered_in_issue_year(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2024-06-01")
        self.assertTrue(inv.number.startswith("INV-2024-"), inv.number)
        inv2 = self.svc.create_invoice(self.ana.id, issue_date="2026-01-10")
        self.assertTrue(inv2.number.startswith("INV-2026-0001"), inv2.number)
    def test_D4_csv_formula_injection_neutralised(self):
        evil = self.svc.add_client("=2+5+cmd|' /C calc'!A0")
        inv = self.svc.create_invoice(evil.id, issue_date="2026-12-01")
        text = ledger_to_csv(self.svc.list_invoices(), {evil.id: evil, self.ana.id: self.ana})
        self.assertIn("'=2+5", text)
    def test_D5_bad_issue_date_raises_flow_error(self):
        with self.assertRaises(InvoiceFlowError):
            self.svc.create_invoice(self.ana.id, issue_date="01/12/2026")
    def test_D5_bad_payment_date_raises_flow_error(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "S", 1, "10.00"); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError):
            self.svc.record_payment(inv.id, "10.00", paid_on="bad-date")
    def test_D5_empty_payment_method_raises_flow_error(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "S", 1, "10.00"); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError):
            self.svc.record_payment(inv.id, "10.00", paid_on="2026-12-05", method=" ")
    def test_D6_payment_before_issue_rejected(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "S", 1, "10.00"); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError):
            self.svc.record_payment(inv.id, "10.00", paid_on="2020-01-01")
    def test_D6_future_payment_rejected(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "S", 1, "10.00"); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError):
            self.svc.record_payment(inv.id, "10.00", paid_on="2099-01-01")
    def test_D7_scientific_notation_rejected(self):
        with self.assertRaises(MoneyError): parse_money("1e3")
    def test_D7_underscore_rejected(self):
        with self.assertRaises(MoneyError): parse_money("1_000.00")
    def test_D7_grouped_thousands_still_ok(self):
        self.assertEqual(parse_money("1,234.56"), 123456)

if __name__ == "__main__": unittest.main()
