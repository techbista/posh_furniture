# Daily Stock Report & Stock Ledger

Technical module: `daily_stock_ledger` · Odoo 19.0 · Author: **Techbista** · License: LGPL-3

Historical inventory reporting for any period, warehouse, individual internal location,
product, category, lot or serial number: a **Daily Stock Report** (Whole Period / Day by Day)
and a transaction-level **Stock Ledger** with a running balance. Both are built on one shared
calculation engine so the numbers never disagree with each other.

## Where things live

```
models/
  stock_movement_engine.py    AbstractModel 'stock.movement.engine' - the ONLY place that
                               resolves scope, classifies movements, signs quantities, computes
                               opening/closing and reconciliation. Nothing else is allowed to.
  stock_movement_config.py    Per-company Fast/Slow/Non-Moving thresholds.
  stock_excel_export.py       Shared XLSX writer helpers (used by both reports).
  daily_stock_report.py       Report header + refresh/PDF-grouping/Excel-export logic.
  daily_stock_report_line.py  Persisted, calculated result rows (never hand-editable).
wizard/
  stock_ledger_wizard.py      Stock Ledger filter + generation + Excel export.
  stock_ledger_line.py        Transient ledger rows (opening balance + every transaction).
views/, report/, security/, data/, tests/
```

## The calculation model (read this before touching the engine)

Every completed `stock.move.line` (`state = 'done'`) is looked at from the point of view of a
**reporting scope**: a set of internal `stock.location` ids resolved from the selected
warehouses/locations (`stock_movement_engine._get_reporting_scope_location_ids`). Transit
locations are never part of the scope, so a move into/out of transit behaves like any other
move that crosses the scope boundary.

For a move with quantity `Q` (in the product's own UoM, via `quantity_product_uom`) from
`location_id` to `location_dest_id`:

- **Source in scope, destination outside** → one entry, `-Q`, attributed to the source location.
- **Destination in scope, source outside** → one entry, `+Q`, attributed to the destination.
- **Both in scope** → two entries: `-Q` (transfer_out) at the source, `+Q` (transfer_in) at the
  destination. Summing both back together nets to zero automatically - that's what makes
  "transfers between two selected warehouses don't change the consolidated total" (section 3.2 of
  the spec) fall out of the model for free, instead of being a special case.
- **Both outside** → ignored.

The classification code (`vendor_receipt`, `customer_delivery`, `scrap`, `adjustment_in/out`,
`manufacturing_in/out`, `transfer_in/out`, `customer_return`, `vendor_return`, `other_in/out`) is
decided from the *other* side's location `usage` (`supplier`, `customer`, `production`,
`inventory`) plus `stock.move.scrap_id` / `is_inventory`, in the mandatory priority order
(scrap → adjustment → manufacturing → vendor receipt → customer return → customer delivery →
vendor return → internal transfer → other). **It is never guessed from document names.**

Manufacturing detection uses the `production` location usage, not `mrp.production`/
`raw_material_production_id`. That is what lets this module install and work with **just**
`stock` + `product` + `mail` - Manufacturing stays fully optional, exactly as required.

Opening stock is the sum of every signed entry **before** the period start - never read from
`stock.quant` - so backdated transactions are always reflected correctly (section 7.4).

All report lines are generated at `(product, bucket_location, date-or-none)` granularity. A
"Whole Period" report with several locations selected will show one row per
product-per-location; group/sum them in the list view (or via the pivot) to see the
consolidated number. This was a deliberate simplification: it makes the "Group By" field
(Product / Category / Warehouse / Location / Date) a live, native Odoo list/pivot grouping
instead of a second, parallel aggregation path that could silently disagree with it.

## What's implemented

- Daily Stock Report: Whole Period and Day by Day, all 13 classification columns + Net
  Transfer + Manufacturing/Other + Closing, KPIs (Products Reported / Fast / Slow / Non-Moving),
  Refresh, Print PDF, Export to Excel, Analyze (native pivot/graph on the stored lines).
- **Operation** (`operation_id`, `daily.stock.report.line`): on Day by Day reports, each
  inventory operation (`stock.picking`) that touched a product on a given day gets its own row
  - instead of one row per day holding the day's total - with a continuous running
  opening/closing threaded across operations and across days (`_build_day_by_day_lines`).
  Movements with no operation document (scrap, inventory adjustments, manufacturing) still get
  grouped per day (`operation_id = False`), since there is no document to point to. Whole
  Period rows stay aggregated per product (`operation_id` always empty there), matching section
  5.5. Shown as its own column in the list view, the PDF and the Excel export.
- Stock Ledger: Opening Balance row, running balance over **all** transactions regardless of the
  display filter, per-lot/serial balances when a lot filter is applied, drill-down to the
  source document, Print PDF, Export to Excel.
- Configurable classification (`stock.movement.config`): evaluation window, fast/slow
  thresholds, inactivity period, whether manufacturing consumption / internal transfers count as
  outgoing activity.
- Multi-company: every model is company-scoped by an `ir.rule`; the engine never mixes
  companies; `stock.movement.config` is one row per company.
- Security: reuses `stock.group_stock_user` / `stock.group_stock_manager` rather than inventing
  new groups, since this module only adds reporting on top of data those groups already see.
- Automated tests (`tests/`, 26 test methods, all passing under `--test-tags /daily_stock_ledger`):
  classification for every movement type, Check A (closing = opening + net movement), Check B
  (day-to-day continuity), Check C (whole period closing = last day's closing), Check D (ledger
  closing = report closing), Check E/H (per-location sum = consolidated, transfer nets to zero),
  Check G (scrap is separate from adjustment), the 92-day Day-by-Day limit, an empty report, a
  product with opening stock but no period movement, ledger filtering not corrupting the running
  balance, and a second company's stock never leaking into the first company's report.

## PDF report fix

The Daily Stock Report PDF's Subtotal and Grand Total rows used to sum every row's
`opening_qty`/`closing_qty` directly. That is wrong whenever a product has more than one row in
the same table (which happens on every Day by Day report, and now happens even more often with
per-operation rows): summing several of a product's own point-in-time balances together produces
a number with no business meaning (the exact anti-pattern section 13 warns about for pivots).
`daily.stock.report._opening_closing_totals()` fixes this: for each product it takes the
*earliest* row's Opening and the *latest* row's Closing, then sums across products. This is used
for both the per-date Subtotal and the report-wide Grand Total, so the Grand Total's
Opening/Closing now correctly reconciles with the same scope's Whole Period report.

## Known simplifications (read before extending)

- **Pivot and summed totals**: Odoo's native pivot/list "sum" a measure across whatever rows are
  grouped together. `closing_qty` is only meaningful *per date* in Day-by-Day data - summing it
  across several dates (e.g. collapsing the Date grouping) produces a number with no business
  meaning. This is a known limitation of using the native pivot widget as asked for in section
  13; there is no custom aggregation guard against it.
- **"Responsible User"** on the ledger is the stock move's `create_uid`, not a dedicated
  "responsible" field - `stock.picking` in Odoo 19 Community has no such field.
- **Ledger drill-down** supports Scrap Orders, `stock.picking` and raw `stock.move`. A
  Manufacturing Order link was dropped on purpose: wiring `stock.ledger.line` to
  `mrp.production` would make the whole module depend on `mrp`, which section 9 explicitly
  forbids ("the base module must work without Manufacturing installed").
- **Excel "Stock Ledger" sheet on the Daily Stock Report export** is a per-product net-movement
  summary for that report's own scope/period, not a full transaction list - use the Stock Ledger
  menu's own Export to Excel for the full transaction-level sheet.
- **Lot/serial-level daily report rows** are not split out; the Daily Stock Report works at
  product granularity. The Stock Ledger does support per-lot running balances when you filter by
  lot/serial.
- **Check F** from the spec (cross-check against Odoo's own "inventory at date" valuation) is not
  automated; the tests instead cross-check the engine against itself (ledger vs. report, Whole
  Period vs. Day-by-Day, per-location sum vs. consolidated), which is what actually catches a
  regression in this engine.
- Of the 28 scenario list in the original brief, the ones not covered by an explicit automated
  test are: multiple-lot and multiple-company **combined**, and a live "refresh after a new
  completed movement" test (refresh is exercised by every test that calls `action_refresh`
  twice with different fixtures already in place, just not in a single dedicated test method).

## Installing / running locally

The module lives at `instances/local-dev-for-presales/daily_stock_ledger`. It is **not** in
`config/odoo.conf`'s `addons_path` by default - add it there, or pass `--addons-path` on the
command line, per the workspace's `CLAUDE.md`.

```bash
.venv/bin/python core/odoo/odoo-bin -c config/odoo.conf -d <your_db> \
  --addons-path=/home/odoo/odoo19/core/odoo/addons,/home/odoo/odoo19/core/enterprise,/home/odoo/odoo19/instances/local-dev-for-presales \
  -i daily_stock_ledger
```

Run the tests:

```bash
.venv/bin/python core/odoo/odoo-bin -c config/odoo.conf -d <your_db> \
  --addons-path=/home/odoo/odoo19/core/odoo/addons,/home/odoo/odoo19/core/enterprise,/home/odoo/odoo19/instances/local-dev-for-presales \
  -u daily_stock_ledger --test-enable --test-tags /daily_stock_ledger --stop-after-init
```

Once installed: **Inventory → Reporting → Daily Stock Report** / **Stock Ledger**.
**Inventory → Configuration → Daily Stock Ledger Settings** for the classification thresholds.
