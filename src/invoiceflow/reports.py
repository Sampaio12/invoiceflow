"""Reports: summary, aging buckets, monthly revenue, top clients.
Cancelled invoices are excluded from money totals; drafts count as pipeline,
never as revenue."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from .models import Invoice, parse_date

AGING_BUCKETS = ("current", "1-30", "31-60", "61-90", "90+")


def _live(invoices):
    return [i for i in invoices if i.status != "cancelled"]


def summary(invoices, today=None) -> dict:
    today = today or date.today()
    live = _live(invoices)
    invoiced = sum(i.total_cents for i in live if i.status != "draft")
    collected = sum(i.paid_cents for i in live)
    outstanding = sum(i.balance_cents for i in live if i.status != "draft")
    overdue = [i for i in live if i.effective_status(today) == "overdue"]
    return {
        "invoices_total": len(invoices),
        "invoices_draft": sum(1 for i in live if i.status == "draft"),
        "invoices_paid": sum(1 for i in live if i.status == "paid"),
        "invoices_overdue": len(overdue),
        "invoiced_cents": invoiced,
        "collected_cents": collected,
        "outstanding_cents": outstanding,
        "overdue_cents": sum(i.balance_cents for i in overdue),
        "draft_pipeline_cents": sum(i.total_cents for i in live if i.status == "draft"),
    }


def aging(invoices, today=None) -> dict:
    today = today or date.today()
    buckets = {b: {"count": 0, "cents": 0} for b in AGING_BUCKETS}
    for inv in _live(invoices):
        if inv.status == "draft" or inv.balance_cents <= 0:
            continue
        days = (today - parse_date(inv.due_date)).days
        if days <= 0:
            key = "current"
        elif days <= 30:
            key = "1-30"
        elif days <= 60:
            key = "31-60"
        elif days <= 90:
            key = "61-90"
        else:
            key = "90+"
        buckets[key]["count"] += 1
        buckets[key]["cents"] += inv.balance_cents
    return buckets


def revenue_by_month(invoices) -> dict:
    """Collected money grouped by payment month (YYYY-MM), sorted."""
    out = defaultdict(int)
    for inv in _live(invoices):
        for p in inv.payments:
            out[p.paid_on[:7]] += p.amount_cents
    return dict(sorted(out.items()))


def top_clients(invoices, clients_by_id, limit=10) -> list:
    totals = defaultdict(lambda: {"invoiced_cents": 0, "collected_cents": 0, "invoices": 0})
    for inv in _live(invoices):
        t = totals[inv.client_id]
        if inv.status != "draft":
            t["invoiced_cents"] += inv.total_cents
        t["collected_cents"] += inv.paid_cents
        t["invoices"] += 1
    rows = []
    for cid, t in totals.items():
        client = clients_by_id.get(cid)
        rows.append({"client_id": cid, "client_name": client.name if client else cid, **t})
    rows.sort(key=lambda r: (-r["invoiced_cents"], r["client_name"].lower()))
    return rows[:limit]
