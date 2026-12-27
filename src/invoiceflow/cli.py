"""Command line interface. Exit codes: 0 ok, 1 business error, 2 usage error."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

from . import __version__
from .exporters import invoice_to_html, invoice_to_markdown, invoice_to_text, ledger_to_csv
from .money import format_money
from .reports import aging, revenue_by_month, summary, top_clients
from .service import InvoiceFlowError, InvoiceService
from .storage import StoreError

DEFAULT_DB = os.environ.get("INVOICEFLOW_DB", "invoiceflow-data.json")
CONFIG_PATH = os.environ.get("INVOICEFLOW_CONFIG", "invoiceflow-config.json")


def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        if not isinstance(cfg, dict):
            raise InvoiceFlowError("config file must be a JSON object")
        return cfg
    return {}


def build_parser():
    p = argparse.ArgumentParser(prog="invoiceflow",
                                description="Invoicing for freelancers and small businesses.")
    p.add_argument("--version", action="version", version=f"invoiceflow {__version__}")
    p.add_argument("--db", default=DEFAULT_DB, help="data file (default: %(default)s)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("demo", help="run a self-contained demo and print the results")

    c = sub.add_parser("client", help="manage clients")
    cs = c.add_subparsers(dest="client_cmd", required=True)
    a = cs.add_parser("add"); a.add_argument("name"); a.add_argument("--email", default="")
    a.add_argument("--company", default=""); a.add_argument("--phone", default="")
    a.add_argument("--address", default=""); a.add_argument("--tax-id", default="")
    a.add_argument("--notes", default="")
    l = cs.add_parser("list"); l.add_argument("--query", default="")
    s = cs.add_parser("show"); s.add_argument("id")
    u = cs.add_parser("update"); u.add_argument("id")
    for f in ("name", "email", "company", "phone", "address", "tax-id", "notes"):
        u.add_argument(f"--{f}", default=None)
    r = cs.add_parser("remove"); r.add_argument("id")

    i = sub.add_parser("invoice", help="manage invoices")
    isub = i.add_subparsers(dest="invoice_cmd", required=True)
    cr = isub.add_parser("create"); cr.add_argument("client_id")
    cr.add_argument("--issue-date", default=None); cr.add_argument("--due-days", type=int, default=None)
    cr.add_argument("--due-date", default=None); cr.add_argument("--discount-percent", default="0")
    cr.add_argument("--tax-percent", default=None); cr.add_argument("--currency", default=None)
    cr.add_argument("--notes", default="")
    ai = isub.add_parser("add-item"); ai.add_argument("invoice")
    ai.add_argument("description"); ai.add_argument("--qty", type=int, default=1)
    ai.add_argument("--price", required=True)
    ri = isub.add_parser("remove-item"); ri.add_argument("invoice"); ri.add_argument("index", type=int)
    li = isub.add_parser("list"); li.add_argument("--status", default=None)
    li.add_argument("--client", default=None); li.add_argument("--query", default="")
    sh = isub.add_parser("show"); sh.add_argument("invoice")
    for name in ("send", "cancel"):
        x = isub.add_parser(name); x.add_argument("invoice")
    pay = isub.add_parser("pay"); pay.add_argument("invoice"); pay.add_argument("amount")
    pay.add_argument("--date", default=None); pay.add_argument("--method", default="bank_transfer")
    pay.add_argument("--reference", default="")
    isub.add_parser("refresh", help="mark past-due invoices as overdue")

    e = sub.add_parser("export", help="export documents")
    es = e.add_subparsers(dest="export_cmd", required=True)
    ei = es.add_parser("invoice"); ei.add_argument("invoice")
    ei.add_argument("--format", choices=["text", "html", "markdown"], default="text")
    ei.add_argument("--out", default=None)
    el = es.add_parser("ledger"); el.add_argument("--out", default=None)

    rp = sub.add_parser("report", help="reports")
    rs = rp.add_subparsers(dest="report_cmd", required=True)
    rs.add_parser("summary"); rs.add_parser("aging")
    rm = rs.add_parser("monthly")
    rt = rs.add_parser("top-clients"); rt.add_argument("--limit", type=int, default=10)
    return p


def _clients_by_id(svc):
    return {c.id: c for c in svc.list_clients()}


def run_demo(out=sys.stdout):
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "demo.json")
    svc = InvoiceService(path, {"business_name": "Nova Studio", "currency": "USD",
                                "default_tax_percent": "10", "default_due_days": 14})
    ana = svc.add_client("Ana Ribeiro", email="ana@brightretail.example", company="Bright Retail")
    svc.add_client("Carlos Mendes", email="carlos@logifast.example", company="LogiFast")
    inv = svc.create_invoice(ana.id, issue_date="2026-12-01")
    svc.add_item(inv.id, "Website redesign", 1, "2400.00")
    svc.add_item(inv.id, "Hosting setup", 2, "150.00")
    inv = svc.send_invoice(inv.id)
    inv = svc.record_payment(inv.id, "1000.00", paid_on="2026-12-10", method="pix")
    print(f"Demo store: {path}", file=out)
    print(invoice_to_text(inv, ana, "Nova Studio"), file=out)
    s = summary(svc.list_invoices())
    print(f"Summary: invoiced={format_money(s['invoiced_cents'])} "
          f"collected={format_money(s['collected_cents'])} "
          f"outstanding={format_money(s['outstanding_cents'])}", file=out)
    return 0


def main(argv=None, out=sys.stdout) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "demo":
        return run_demo(out)
    try:
        svc = InvoiceService(args.db, load_config())
        cur = svc.config["currency"]
        if args.cmd == "client":
            if args.client_cmd == "add":
                c = svc.add_client(args.name, args.email, args.company, args.phone,
                                   args.address, args.tax_id, args.notes)
                print(f"Client created: {c.id}  {c.name}", file=out)
            elif args.client_cmd == "list":
                for c in svc.list_clients(args.query):
                    print(f"{c.id}  {c.name:<28} {c.company:<24} {c.email}", file=out)
            elif args.client_cmd == "show":
                c = svc.get_client(args.id)
                print(json.dumps(c.to_dict(), indent=2, ensure_ascii=False), file=out)
            elif args.client_cmd == "update":
                fields = {k.replace("-", "_"): v for k in
                          ("name", "email", "company", "phone", "address", "tax_id", "notes")
                          if (v := getattr(args, k.replace("-", "_"))) is not None}
                c = svc.update_client(args.id, **fields)
                print(f"Client updated: {c.id}  {c.name}", file=out)
            elif args.client_cmd == "remove":
                svc.remove_client(args.id)
                print(f"Client removed: {args.id}", file=out)
        elif args.cmd == "invoice":
            if args.invoice_cmd == "create":
                inv = svc.create_invoice(args.client_id, args.issue_date, args.due_days,
                                         args.due_date, args.discount_percent, args.tax_percent,
                                         args.currency, args.notes)
                print(f"Invoice created: {inv.number} (id {inv.id}, due {inv.due_date})", file=out)
            elif args.invoice_cmd == "add-item":
                inv = svc.add_item(args.invoice, args.description, args.qty, args.price)
                print(f"{inv.number}: {len(inv.items)} item(s), total "
                      f"{format_money(inv.total_cents, inv.currency)}", file=out)
            elif args.invoice_cmd == "remove-item":
                inv = svc.remove_item(args.invoice, args.index)
                print(f"{inv.number}: {len(inv.items)} item(s) left", file=out)
            elif args.invoice_cmd == "list":
                for inv in svc.list_invoices(args.status, args.client, args.query):
                    client = svc.get_client(inv.client_id)
                    print(f"{inv.number}  {inv.effective_status():<15} {client.name:<24} "
                          f"total {format_money(inv.total_cents, inv.currency):>14}  "
                          f"balance {format_money(inv.balance_cents, inv.currency):>14}", file=out)
            elif args.invoice_cmd == "show":
                inv = svc.get_invoice(args.invoice)
                print(invoice_to_text(inv, svc.get_client(inv.client_id),
                                      svc.config["business_name"]), file=out, end="")
            elif args.invoice_cmd == "send":
                inv = svc.send_invoice(args.invoice)
                print(f"Sent: {inv.number} on {inv.sent_at}", file=out)
            elif args.invoice_cmd == "pay":
                inv = svc.record_payment(args.invoice, args.amount, args.date,
                                         args.method, args.reference)
                print(f"{inv.number}: paid {format_money(inv.paid_cents, inv.currency)}, "
                      f"balance {format_money(inv.balance_cents, inv.currency)}, status {inv.status}",
                      file=out)
            elif args.invoice_cmd == "cancel":
                inv = svc.cancel_invoice(args.invoice)
                print(f"Cancelled: {inv.number}", file=out)
            elif args.invoice_cmd == "refresh":
                n = svc.refresh_statuses()
                print(f"{n} invoice(s) marked overdue.", file=out)
        elif args.cmd == "export":
            if args.export_cmd == "invoice":
                inv = svc.get_invoice(args.invoice)
                client = svc.get_client(inv.client_id)
                text = {"text": invoice_to_text, "html": invoice_to_html,
                        "markdown": invoice_to_markdown}[args.format](
                            inv, client, svc.config["business_name"])
            else:
                text = ledger_to_csv(svc.list_invoices(), _clients_by_id(svc))
            if args.out:
                with open(args.out, "w", encoding="utf-8") as fh:
                    fh.write(text)
                print(f"Wrote {args.out}", file=out)
            else:
                print(text, file=out, end="")
        elif args.cmd == "report":
            invoices = svc.list_invoices()
            if args.report_cmd == "summary":
                s = summary(invoices)
                for k, v in s.items():
                    label = k.replace("_", " ")
                    val = format_money(v, cur) if k.endswith("_cents") else v
                    print(f"{label:<24} {val}", file=out)
            elif args.report_cmd == "aging":
                for bucket, v in aging(invoices).items():
                    print(f"{bucket:<8} {v['count']:>3} invoice(s)  "
                          f"{format_money(v['cents'], cur)}", file=out)
            elif args.report_cmd == "monthly":
                for month, cents in revenue_by_month(invoices).items():
                    print(f"{month}  {format_money(cents, cur)}", file=out)
            elif args.report_cmd == "top-clients":
                for row in top_clients(invoices, _clients_by_id(svc), args.limit):
                    print(f"{row['client_name']:<28} invoiced "
                          f"{format_money(row['invoiced_cents'], cur):>14}  collected "
                          f"{format_money(row['collected_cents'], cur):>14}", file=out)
        return 0
    except (InvoiceFlowError, StoreError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
