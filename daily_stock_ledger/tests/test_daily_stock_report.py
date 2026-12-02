# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import date, timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestDailyStockReport(DailyStockLedgerCase):

    def _report(self, **kwargs):
        vals = {
            'date_from': date(2026, 10, 1),
            'date_to': date(2026, 10, 10),
            'breakdown': 'whole',
            'warehouse_ids': [(6, 0, [self.wh_doh.id])],
            'company_id': self.company.id,
        }
        vals.update(kwargs)
        return self.env['daily.stock.report'].create(vals)

    def test_whole_period_reconciliation(self):
        """Check A: Closing = Opening + Net Movement."""
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 100,
            self.wh_doh.in_type_id, date='2026-10-02 10:00:00',
        )
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 30,
            self.wh_doh.out_type_id, date='2026-10-05 10:00:00',
        )
        report = self._report()
        report.action_refresh()
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(len(line), 1)
        self.assertEqual(line.opening_qty, 0.0)
        self.assertEqual(line.vendor_receipt_qty, 100.0)
        self.assertEqual(line.customer_delivery_qty, 30.0)
        self.assertEqual(line.closing_qty, 70.0)

    def test_product_with_opening_but_no_period_movement(self):
        """Acceptance check #26."""
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 15,
            self.wh_doh.in_type_id, date='2026-09-01 10:00:00',
        )
        report = self._report()
        report.action_refresh()
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(line.opening_qty, 15.0)
        self.assertEqual(line.closing_qty, 15.0)

    def test_day_by_day_continuity(self):
        """Check B: next movement day's opening == previous movement day's
        closing, and section 3.4: only movement dates are emitted."""
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 60,
            self.wh_doh.in_type_id, date='2026-10-02 09:00:00',
        )
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 45,
            self.wh_doh.out_type_id, date='2026-10-05 09:00:00',
        )
        report = self._report(breakdown='day_by_day')
        report.action_refresh()
        lines = report.line_ids.filtered(lambda l: l.product_id == self.product_a).sorted('date')
        self.assertEqual(len(lines), 2, 'only the two movement dates should appear')
        self.assertEqual(lines[0].date, date(2026, 10, 2))
        self.assertEqual(lines[0].opening_qty, 0.0)
        self.assertEqual(lines[0].closing_qty, 60.0)
        self.assertEqual(lines[1].date, date(2026, 10, 5))
        self.assertEqual(lines[1].opening_qty, 60.0, 'Check B: opening must equal previous closing')
        self.assertEqual(lines[1].closing_qty, 15.0)
        self.assertTrue(lines[0].operation_id and lines[1].operation_id)
        self.assertNotEqual(lines[0].operation_id, lines[1].operation_id)

    def test_day_by_day_splits_by_operation(self):
        """Two distinct operations on the same day must appear as two
        separate, individually-traceable rows with a continuous running
        balance threaded between them."""
        receipt = self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 60,
            self.wh_doh.in_type_id, date='2026-10-02 08:00:00',
        )
        delivery = self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 20,
            self.wh_doh.out_type_id, date='2026-10-02 10:00:00',
        )
        report = self._report(breakdown='day_by_day')
        report.action_refresh()
        lines = report.line_ids.filtered(lambda l: l.product_id == self.product_a).sorted('id')
        self.assertEqual(len(lines), 2, 'same-day, different operations must not be folded together')
        self.assertEqual(lines[0].operation_id, receipt.picking_id)
        self.assertEqual(lines[0].opening_qty, 0.0)
        self.assertEqual(lines[0].closing_qty, 60.0)
        self.assertEqual(lines[1].operation_id, delivery.picking_id)
        self.assertEqual(lines[1].opening_qty, 60.0)
        self.assertEqual(lines[1].closing_qty, 40.0)

    def test_whole_period_has_no_operation(self):
        """Whole Period rows stay aggregated per product; operation_id must
        not be set since many operations can feed one row."""
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 10,
            self.wh_doh.in_type_id, date='2026-10-02 08:00:00',
        )
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 5,
            self.wh_doh.in_type_id, date='2026-10-03 08:00:00',
        )
        report = self._report(breakdown='whole')
        report.action_refresh()
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(len(line), 1)
        self.assertFalse(line.operation_id)

    def test_whole_period_closing_equals_final_day_closing(self):
        """Check C."""
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 60,
            self.wh_doh.in_type_id, date='2026-10-02 09:00:00',
        )
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 45,
            self.wh_doh.out_type_id, date='2026-10-05 09:00:00',
        )
        whole = self._report(breakdown='whole')
        whole.action_refresh()
        day_by_day = self._report(breakdown='day_by_day')
        day_by_day.action_refresh()
        whole_line = whole.line_ids.filtered(lambda l: l.product_id == self.product_a)
        last_day_line = day_by_day.line_ids.filtered(lambda l: l.product_id == self.product_a).sorted('date')[-1]
        self.assertEqual(whole_line.closing_qty, last_day_line.closing_qty)

    def test_92_day_limit(self):
        report = self._report(
            breakdown='day_by_day', date_from=date(2026, 1, 1), date_to=date(2026, 6, 1),
        )
        with self.assertRaises(UserError):
            report.action_refresh()

    def test_requires_scope(self):
        report = self._report(warehouse_ids=[(6, 0, [])], location_ids=[(6, 0, [])])
        with self.assertRaises(UserError):
            report.action_refresh()

    def test_empty_report(self):
        report = self._report(date_from=date(2020, 1, 1), date_to=date(2020, 1, 2))
        report.action_refresh()
        self.assertEqual(report.state, 'done')
        self.assertFalse(report.line_ids)
        self.assertEqual(report.products_reported_count, 0)
