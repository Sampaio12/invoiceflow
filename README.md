# InvoiceFlow

**Invoicing for freelancers and small businesses — clients, invoices, partial payments, overdue tracking and reports, in one dependency-free Python tool.**

![Version](https://img.shields.io/badge/version-1.0.0-blue) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green) ![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![Tests](https://img.shields.io/badge/tests-94%20passing-brightgreen)

![InvoiceFlow demo — real terminal output](assets/demo.svg)

> Full real output: [docs/demo-output.txt](docs/demo-output.txt)

## Why

Freelancers and small teams lose money in spreadsheets: invoices that were never sent, payments that were never matched, overdue balances nobody noticed. InvoiceFlow keeps the whole billing cycle in one local file with strict rules — an invoice cannot be sent empty, a payment cannot exceed the open balance, a paid invoice cannot be cancelled, and money is stored as integer cents (parsed with `Decimal`), so rounding never invents or loses a cent.

## Features

- **Clients** — create, search, update and remove (removal is blocked while invoices exist, preserving the audit trail)
- **Invoices** — yearly sequential numbering (`INV-2026-0001`), line items, percentage discount and tax, any 3-letter currency
- **Lifecycle** — `draft → sent → partially_paid → paid`, plus `overdue` and `cancelled`, with every illegal transition rejected
- **Partial payments** — multiple payments per invoice, overpayment rejected, automatic `paid` when the balance reaches zero
- **Overdue tracking** — `invoice refresh` marks past-due invoices; listings and reports always show the *effective* status
- **Reports** — summary (invoiced / collected / outstanding / overdue), aging buckets (current, 1–30, 31–60, 61–90, 90+), revenue by month, top clients
- **Exports** — invoice as text, Markdown or standalone HTML (fully escaped — client names cannot inject markup), and a CSV ledger of all invoices
- **Safe storage** — one JSON file, atomic writes, automatic `.bak` backup, schema versioning; a corrupt file raises an error instead of being silently overwritten
- **Zero dependencies** — Python 3.10+ standard library only; exit codes `0/1/2` for scripts and CI

## Install

```bash
git clone https://github.com/Sampaio12/invoiceflow.git
cd invoiceflow
PYTHONPATH=src python3 -m invoiceflow demo   # no install needed
```

Optional: `pip install .` provides the `invoiceflow` command.

## Quick start

```bash
export PYTHONPATH=src
python3 -m invoiceflow client add "Ana Ribeiro" --email ana@brightretail.example --company "Bright Retail"
python3 -m invoiceflow invoice create CLI-0001 --issue-date 2026-12-01
python3 -m invoiceflow invoice add-item INV-2026-0001 "Website redesign" --qty 1 --price 2400.00
python3 -m invoiceflow invoice add-item INV-2026-0001 "Hosting setup" --qty 2 --price 150.00
python3 -m invoiceflow invoice send INV-2026-0001
python3 -m invoiceflow invoice pay INV-2026-0001 1000.00 --method pix
python3 -m invoiceflow invoice show INV-2026-0001
python3 -m invoiceflow report summary
python3 -m invoiceflow report aging
python3 -m invoiceflow export invoice INV-2026-0001 --format html --out invoice.html
python3 -m invoiceflow export ledger --out ledger.csv
```

Real output of the demo invoice (verbatim from [docs/demo-output.txt](docs/demo-output.txt), captured 2026-12-27 — the due date has passed, so the effective status is `overdue`):

```text
Nova Studio
Invoice INV-2026-0001  [overdue]
Issued: 2026-12-01   Due: 2026-12-15
Bill to: Ana Ribeiro (Bright Retail)
Email: ana@brightretail.example
--------------------------------------------------------
Website redesign                 x1   USD 2,400.00 USD 2,400.00
Hosting setup                    x2     USD 150.00   USD 300.00
--------------------------------------------------------
Subtotal                                    USD 2,700.00
Tax (10%)                                     USD 270.00
TOTAL                                       USD 2,970.00
Paid                                        USD 1,000.00
BALANCE DUE                                 USD 1,970.00

Summary: invoiced=USD 2,970.00 collected=USD 1,000.00 outstanding=USD 1,970.00
```

## Configuration

Copy `invoiceflow-config.example.json` to `invoiceflow-config.json` (or set `INVOICEFLOW_CONFIG`):

```json
{ "business_name": "Nova Studio", "currency": "USD",
  "default_tax_percent": "10", "default_due_days": 14, "invoice_prefix": "INV" }
```

The data file defaults to `invoiceflow-data.json` (`--db` or `INVOICEFLOW_DB` to change).

## Architecture

```text
src/invoiceflow/
  money.py      Decimal parsing, integer-cents math, percent + formatting
  models.py     Client / LineItem / Payment / Invoice with strict validation and totals
  storage.py    JSON store: atomic write, .bak backup, schema version, corruption guard
  service.py    Business rules: CRUD, lifecycle transitions, payments, search, overdue refresh
  reports.py    Summary, aging buckets, monthly revenue, top clients
  exporters.py  Text / Markdown / HTML invoices (escaped) and the CSV ledger
  cli.py        argparse CLI (client / invoice / export / report / demo), exit codes 0/1/2
tests/          94 unittest tests (money, models, service, reports, exports, CLI, storage)
```

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
# Ran 94 tests — OK
```

The full test matrix (id, scenario, expected, obtained, evidence, status) is in [TESTES.md](TESTES.md).

## Security notes

- No secrets, no network, no telemetry — all data stays in your local JSON file.
- All user input is validated (emails, dates, currencies, quantities, amounts); HTML export escapes every interpolated value.
- Money never touches binary floats: parsing uses `Decimal`, storage uses integer cents.

## Contributing

Issues and pull requests are welcome. Please keep the zero-dependency rule, add tests for new rules, and run the full suite before opening a PR.

## License

MIT — © Marcelo Sampaio. See [LICENSE](LICENSE).

*Leia em português: [README.pt-BR.md](README.pt-BR.md)*
