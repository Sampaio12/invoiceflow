import sys, os, tempfile, unittest
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from invoiceflow.service import InvoiceService, InvoiceFlowError
from invoiceflow import reports
from invoiceflow.exporters import invoice_to_text, invoice_to_html, invoice_to_markdown, ledger_to_csv

class ServiceBase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "data.json")
        self.svc = InvoiceService(self.db, {"currency": "USD", "default_tax_percent": "0",
                                           "default_due_days": 14, "business_name": "Studio"})
        self.ana = self.svc.add_client("Ana Ribeiro", email="ana@bright.example", company="Bright")
    def _invoice_with(self, price="100.00", qty=1):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "Service", qty, price)
        return self.svc.get_invoice(inv.id)

class ClientTests(ServiceBase):
    def test_ids_sequential(self):
        b = self.svc.add_client("Bruno"); self.assertEqual(b.id, "CLI-0002")
    def test_duplicate_names_allowed_distinct_ids(self):
        b = self.svc.add_client("Ana Ribeiro"); self.assertNotEqual(b.id, self.ana.id)
    def test_get_missing_client(self):
        with self.assertRaises(InvoiceFlowError): self.svc.get_client("CLI-9999")
    def test_search_clients(self):
        self.assertEqual(len(self.svc.list_clients("bright")), 1)
        self.assertEqual(len(self.svc.list_clients("zzz")), 0)
    def test_update_client(self):
        c = self.svc.update_client(self.ana.id, company="Bright Retail")
        self.assertEqual(c.company, "Bright Retail")
    def test_update_unknown_field(self):
        with self.assertRaises(InvoiceFlowError): self.svc.update_client(self.ana.id, hacker="x")
    def test_update_invalid_email_blocked(self):
        with self.assertRaises(InvoiceFlowError): self.svc.update_client(self.ana.id, email="bad")
    def test_remove_client_without_invoices(self):
        b = self.svc.add_client("Bruno"); self.svc.remove_client(b.id)
        with self.assertRaises(InvoiceFlowError): self.svc.get_client(b.id)
    def test_remove_client_with_invoices_blocked(self):
        self._invoice_with()
        with self.assertRaises(InvoiceFlowError): self.svc.remove_client(self.ana.id)
    def test_persistence_across_instances(self):
        svc2 = InvoiceService(self.db)
        self.assertEqual(svc2.get_client(self.ana.id).name, "Ana Ribeiro")

class InvoiceFlowTests(ServiceBase):
    def test_number_format(self):
        inv = self._invoice_with(); self.assertRegex(inv.number, r"^INV-\d{4}-0001$")
    def test_numbers_increment(self):
        self._invoice_with(); inv2 = self._invoice_with(); self.assertTrue(inv2.number.endswith("0002"))
    def test_due_date_default(self):
        inv = self._invoice_with(); self.assertEqual(inv.due_date, "2026-12-15")
    def test_add_item_after_send_blocked(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError): self.svc.add_item(inv.id, "X", 1, "1.00")
    def test_send_empty_blocked(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        with self.assertRaises(InvoiceFlowError): self.svc.send_invoice(inv.id)
    def test_send_zero_total_blocked(self):
        inv = self.svc.create_invoice(self.ana.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "Free", 1, "0")
        with self.assertRaises(InvoiceFlowError): self.svc.send_invoice(inv.id)
    def test_remove_item(self):
        inv = self._invoice_with(); self.svc.add_item(inv.id, "Extra", 1, "10.00")
        inv = self.svc.remove_item(inv.id, 1); self.assertEqual(len(inv.items), 1)
    def test_remove_item_out_of_range(self):
        inv = self._invoice_with()
        with self.assertRaises(InvoiceFlowError): self.svc.remove_item(inv.id, 9)
    def test_partial_then_full_payment(self):
        inv = self._invoice_with("100.00"); self.svc.send_invoice(inv.id)
        inv = self.svc.record_payment(inv.id, "40.00", paid_on="2026-12-05")
        self.assertEqual(inv.status, "partially_paid"); self.assertEqual(inv.balance_cents, 6000)
        inv = self.svc.record_payment(inv.id, "60.00", paid_on="2026-12-06")
        self.assertEqual(inv.status, "paid"); self.assertEqual(inv.paid_at, "2026-12-06")
    def test_overpayment_blocked(self):
        inv = self._invoice_with("100.00"); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError): self.svc.record_payment(inv.id, "100.01")
    def test_payment_on_draft_blocked(self):
        inv = self._invoice_with()
        with self.assertRaises(InvoiceFlowError): self.svc.record_payment(inv.id, "10.00")
    def test_payment_zero_blocked(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        with self.assertRaises(InvoiceFlowError): self.svc.record_payment(inv.id, "0")
    def test_cancel_draft(self):
        inv = self._invoice_with(); inv = self.svc.cancel_invoice(inv.id)
        self.assertEqual(inv.status, "cancelled")
    def test_cancel_paid_blocked(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        self.svc.record_payment(inv.id, "100.00")
        with self.assertRaises(InvoiceFlowError): self.svc.cancel_invoice(inv.id)
    def test_cancel_with_payment_blocked(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        self.svc.record_payment(inv.id, "10.00")
        with self.assertRaises(InvoiceFlowError): self.svc.cancel_invoice(inv.id)
    def test_refresh_marks_overdue(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        n = self.svc.refresh_statuses(today=date(2026, 12, 20)); self.assertEqual(n, 1)
        self.assertEqual(self.svc.get_invoice(inv.id).status, "overdue")
    def test_list_filter_status_and_query(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        self.assertEqual(len(self.svc.list_invoices(status="sent", today=date(2026, 12, 10))), 1)
        self.assertEqual(len(self.svc.list_invoices(status="overdue", today=date(2026, 12, 20))), 1)
        self.assertEqual(len(self.svc.list_invoices(query="ana")), 1)
        self.assertEqual(len(self.svc.list_invoices(query="nobody")), 0)
    def test_invoice_for_missing_client_blocked(self):
        with self.assertRaises(InvoiceFlowError): self.svc.create_invoice("CLI-9999")
    def test_tax_from_config(self):
        svc = InvoiceService(os.path.join(self.dir, "t.json"), {"default_tax_percent": "10"})
        c = svc.add_client("X"); inv = svc.create_invoice(c.id, issue_date="2026-12-01")
        svc.add_item(inv.id, "S", 1, "100.00"); inv = svc.get_invoice(inv.id)
        self.assertEqual(inv.total_cents, 11000)

class ReportExportTests(ServiceBase):
    def _paid_invoice(self):
        inv = self._invoice_with("200.00"); self.svc.send_invoice(inv.id)
        return self.svc.record_payment(inv.id, "200.00", paid_on="2026-12-05")
    def test_summary_counts(self):
        self._paid_invoice(); s = reports.summary(self.svc.list_invoices())
        self.assertEqual(s["collected_cents"], 20000); self.assertEqual(s["invoices_paid"], 1)
        self.assertEqual(s["outstanding_cents"], 0)
    def test_summary_excludes_cancelled(self):
        inv = self._invoice_with(); self.svc.cancel_invoice(inv.id)
        s = reports.summary(self.svc.list_invoices()); self.assertEqual(s["invoiced_cents"], 0)
    def test_aging_buckets(self):
        inv = self._invoice_with(); self.svc.send_invoice(inv.id)
        b = reports.aging(self.svc.list_invoices(), today=date(2027, 2, 1))
        self.assertEqual(b["31-60"]["cents"], 10000)
    def test_revenue_by_month(self):
        self._paid_invoice()
        self.assertEqual(reports.revenue_by_month(self.svc.list_invoices()), {"2026-12": 20000})
    def test_top_clients(self):
        self._paid_invoice()
        rows = reports.top_clients(self.svc.list_invoices(), {self.ana.id: self.ana})
        self.assertEqual(rows[0]["client_name"], "Ana Ribeiro")
    def test_text_export_contents(self):
        inv = self._paid_invoice(); text = invoice_to_text(inv, self.ana, "Studio")
        self.assertIn("INV-", text); self.assertIn("USD 200.00", text)
    def test_html_export_escapes(self):
        evil = self.svc.add_client('<script>alert(1)</script>')
        inv = self.svc.create_invoice(evil.id, issue_date="2026-12-01")
        self.svc.add_item(inv.id, "<b>bold</b>", 1, "10.00"); inv = self.svc.get_invoice(inv.id)
        html = invoice_to_html(inv, evil, "Studio")
        self.assertNotIn("<script>alert(1)</script>", html); self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<b>bold</b>", html)
    def test_markdown_export(self):
        inv = self._paid_invoice(); md = invoice_to_markdown(inv, self.ana, "Studio")
        self.assertIn("| Service | 1 |", md); self.assertIn("Total:", md)
    def test_ledger_csv(self):
        self._paid_invoice()
        csv_text = ledger_to_csv(self.svc.list_invoices(), {self.ana.id: self.ana})
        self.assertIn("number,client", csv_text); self.assertIn("Ana Ribeiro", csv_text)
        self.assertIn("200.00", csv_text)

if __name__ == "__main__": unittest.main()
