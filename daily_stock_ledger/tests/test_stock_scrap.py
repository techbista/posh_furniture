# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import date

from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestStockScrap(DailyStockLedgerCase):
    """Section 3.1 / Check G: Scrap is its own column, counted once, never
    mixed with adjustments or deliveries."""

    def test_scrap_separate_column_and_closing(self):
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 40,
            self.wh_doh.in_type_id, date='2026-10-01 08:00:00',
        )
        self._scrap(self.product_a, self.wh_doh.lot_stock_id.id, 5, date='2026-10-04 08:00:00')
        report = self.env['daily.stock.report'].create({
            'date_from': date(2026, 10, 1), 'date_to': date(2026, 10, 10),
            'breakdown': 'whole', 'warehouse_ids': [(6, 0, [self.wh_doh.id])],
            'company_id': self.company.id,
        })
        report.action_refresh()
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(line.scrap_qty, 5.0)
        self.assertEqual(line.net_adjustment_qty, 0.0)
        self.assertEqual(line.customer_delivery_qty, 0.0)
        self.assertEqual(line.closing_qty, 35.0)
