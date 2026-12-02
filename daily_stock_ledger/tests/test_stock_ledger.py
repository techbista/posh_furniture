# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import date

from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestStockLedger(DailyStockLedgerCase):

    def _wizard(self, **kwargs):
        vals = {
            'date_from': date(2026, 10, 1),
            'date_to': date(2026, 10, 10),
            'warehouse_ids': [(6, 0, [self.wh_doh.id])],
            'company_id': self.company.id,
        }
        vals.update(kwargs)
        return self.env['stock.ledger.wizard'].create(vals)

    def test_opening_balance_row_present(self):
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 20,
            self.wh_doh.in_type_id, date='2026-09-15 10:00:00',
        )
        wizard = self._wizard()
        wizard.action_generate()
        lines = wizard.line_ids.filtered(lambda l: l.product_id == self.product_a).sorted('sequence')
        self.assertEqual(lines[0].transaction_type, 'opening')
        self.assertEqual(lines[0].running_balance, 20.0)

    def test_running_balance_chronological(self):
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 100,
            self.wh_doh.in_type_id, date='2026-10-02 08:00:00',
        )
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 40,
            self.wh_doh.out_type_id, date='2026-10-03 08:00:00',
        )
        wizard = self._wizard()
        wizard.action_generate()
        lines = wizard.line_ids.filtered(lambda l: l.product_id == self.product_a).sorted('sequence')
        balances = lines.mapped('running_balance')
        self.assertEqual(balances, [0.0, 100.0, 60.0])

    def test_filter_does_not_corrupt_balance(self):
        """Section 8.5: filtering to Customer Delivery only must still show
        the correct running balance that includes the vendor receipt."""
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 100,
            self.wh_doh.in_type_id, date='2026-10-02 08:00:00',
        )
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 40,
            self.wh_doh.out_type_id, date='2026-10-03 08:00:00',
        )
        wizard = self._wizard(transaction_type='customer_delivery')
        wizard.action_generate()
        lines = wizard.line_ids.filtered(lambda l: l.product_id == self.product_a).sorted('sequence')
        delivery_line = lines.filtered(lambda l: l.transaction_type == 'customer_delivery')
        self.assertEqual(delivery_line.running_balance, 60.0)

    def test_ledger_closing_matches_daily_report_check_d(self):
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 100,
            self.wh_doh.in_type_id, date='2026-10-02 08:00:00',
        )
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 40,
            self.wh_doh.out_type_id, date='2026-10-03 08:00:00',
        )
        wizard = self._wizard()
        wizard.action_generate()
        last_balance = wizard.line_ids.filtered(
            lambda l: l.product_id == self.product_a
        ).sorted('sequence')[-1].running_balance

        report = self.env['daily.stock.report'].create({
            'date_from': date(2026, 10, 1), 'date_to': date(2026, 10, 10),
            'breakdown': 'whole', 'warehouse_ids': [(6, 0, [self.wh_doh.id])],
            'company_id': self.company.id,
        })
        report.action_refresh()
        report_closing = report.line_ids.filtered(lambda l: l.product_id == self.product_a).closing_qty
        self.assertEqual(last_balance, report_closing)
