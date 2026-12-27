"""Exporters: plain-text, HTML (fully escaped) and Markdown invoices,
plus a CSV ledger of every invoice. No external templating engine."""

from __future__ import annotations

import csv
import html
import io

from .money import format_money


def _lines(inv, client, business_name):
    cur = inv.currency
    yield f"{business_name}"
    yield f"Invoice {inv.number}  [{inv.effective_status()}]"
    yield f"Issued: {inv.issue_date}   Due: {inv.due_date}"
    yield f"Bill to: {client.name}" + (f" ({client.company})" if client.company else "")
    if client.email:
        yield f"Email: {client.email}"
    yield "-" * 56
    for item in inv.items:
        yield (f"{item.description:<32} x{item.quantity:<3} "
               f"{format_money(item.unit_price_cents, cur):>12} "
               f"{format_money(item.total_cents, cur):>12}")
    yield "-" * 56
    yield f"{'Subtotal':<44}{format_money(inv.subtotal_cents, cur):>12}"
    if inv.discount_cents:
        yield f"{'Discount (' + inv.discount_percent + '%)':<44}{format_money(-inv.discount_cents, cur):>12}"
    if inv.tax_cents:
        yield f"{'Tax (' + inv.tax_percent + '%)':<44}{format_money(inv.tax_cents, cur):>12}"
    yield f"{'TOTAL':<44}{format_money(inv.total_cents, cur):>12}"
    if inv.paid_cents:
        yield f"{'Paid':<44}{format_money(inv.paid_cents, cur):>12}"
        yield f"{'BALANCE DUE':<44}{format_money(inv.balance_cents, cur):>12}"
    if inv.notes:
        yield f"Notes: {inv.notes}"


def invoice_to_text(inv, client, business_name="My Business") -> str:
    return "\n".join(_lines(inv, client, business_name)) + "\n"


def invoice_to_markdown(inv, client, business_name="My Business") -> str:
    cur = inv.currency
    out = [f"# Invoice {inv.number}", "",
           f"**From:** {business_name}  ",
           f"**To:** {client.name}" + (f" ({client.company})" if client.company else "") + "  ",
           f"**Issued:** {inv.issue_date} · **Due:** {inv.due_date} · **Status:** {inv.effective_status()}",
           "", "| Description | Qty | Unit | Total |", "|---|---:|---:|---:|"]
    for item in inv.items:
        desc = item.description.replace("|", "\\|")
        out.append(f"| {desc} | {item.quantity} | {format_money(item.unit_price_cents, cur)} "
                   f"| {format_money(item.total_cents, cur)} |")
    out += ["", f"- Subtotal: {format_money(inv.subtotal_cents, cur)}"]
    if inv.discount_cents:
        out.append(f"- Discount ({inv.discount_percent}%): {format_money(-inv.discount_cents, cur)}")
    if inv.tax_cents:
        out.append(f"- Tax ({inv.tax_percent}%): {format_money(inv.tax_cents, cur)}")
    out.append(f"- **Total: {format_money(inv.total_cents, cur)}**")
    if inv.paid_cents:
        out.append(f"- Paid: {format_money(inv.paid_cents, cur)}")
        out.append(f"- **Balance due: {format_money(inv.balance_cents, cur)}**")
    if inv.notes:
        out += ["", f"> {inv.notes}"]
    return "\n".join(out) + "\n"


def invoice_to_html(inv, client, business_name="My Business") -> str:
    e = html.escape
    cur = inv.currency
    rows = "".join(
        f"<tr><td>{e(i.description)}</td><td>{i.quantity}</td>"
        f"<td>{e(format_money(i.unit_price_cents, cur))}</td>"
        f"<td>{e(format_money(i.total_cents, cur))}</td></tr>" for i in inv.items)
    payments = "".join(
        f"<li>{e(p.paid_on)} — {e(format_money(p.amount_cents, cur))} ({e(p.method)})</li>"
        for p in inv.payments)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Invoice {e(inv.number)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:.4rem;text-align:left}}
.num{{text-align:right}}</style></head><body>
<h1>{e(business_name)}</h1>
<h2>Invoice {e(inv.number)} <small>[{e(inv.effective_status())}]</small></h2>
<p>Issued: {e(inv.issue_date)} · Due: {e(inv.due_date)}</p>
<p>Bill to: <strong>{e(client.name)}</strong>{(' (' + e(client.company) + ')') if client.company else ''}</p>
<table><tr><th>Description</th><th>Qty</th><th>Unit</th><th>Total</th></tr>{rows}</table>
<p>Subtotal: {e(format_money(inv.subtotal_cents, cur))}<br>
Discount: {e(format_money(-inv.discount_cents, cur))}<br>
Tax: {e(format_money(inv.tax_cents, cur))}<br>
<strong>Total: {e(format_money(inv.total_cents, cur))}</strong><br>
Paid: {e(format_money(inv.paid_cents, cur))} · <strong>Balance due: {e(format_money(inv.balance_cents, cur))}</strong></p>
{f'<h3>Payments</h3><ul>{payments}</ul>' if payments else ''}
{f'<p><em>{e(inv.notes)}</em></p>' if inv.notes else ''}
</body></html>
"""


def _csv_safe(value: str) -> str:
    """Neutralise spreadsheet formula injection: a cell starting with =, +, - or @
    is prefixed with an apostrophe so Excel/Sheets treat it as text."""
    if value and value[0] in "=+-@":
        return "'" + value
    return value


def ledger_to_csv(invoices, clients_by_id) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["number", "client", "issue_date", "due_date", "status", "currency",
                "subtotal", "discount", "tax", "total", "paid", "balance"])
    for inv in invoices:
        client = clients_by_id.get(inv.client_id)
        def m(c):
            return f"{c // 100}.{abs(c) % 100:02d}" if c >= 0 else f"-{abs(c) // 100}.{abs(c) % 100:02d}"
        w.writerow([_csv_safe(inv.number), _csv_safe(client.name if client else inv.client_id), inv.issue_date,
                    inv.due_date, inv.effective_status(), inv.currency, m(inv.subtotal_cents),
                    m(inv.discount_cents), m(inv.tax_cents), m(inv.total_cents),
                    m(inv.paid_cents), m(inv.balance_cents)])
    return buf.getvalue()
