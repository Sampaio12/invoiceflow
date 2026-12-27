# Changelog

## 1.0.0 — 2026-12-27

- Independent audit fixes before first publication: invoice numbering now follows the
  issue year (not the calendar year); CSV ledger neutralises spreadsheet formula
  injection; API raises InvoiceFlowError consistently (no raw ValueError leaks);
  payment dates before issue or in the future are rejected; money parser rejects
  scientific notation and underscore separators. +10 regression tests (94 total).

- Initial release: clients CRUD with audit-safe removal, invoices with yearly
  sequential numbering, line items, percentage discount/tax, multi-currency.
- Lifecycle draft → sent → partially_paid → paid, overdue and cancelled, with
  illegal transitions rejected; partial payments with overpayment protection.
- Reports: summary, aging buckets, revenue by month, top clients.
- Exports: text / Markdown / HTML (escaped) invoices and a CSV ledger.
- JSON storage with atomic writes, `.bak` backup and schema versioning.
- 94 unittest tests, zero dependencies (Python 3.10+ standard library only).
