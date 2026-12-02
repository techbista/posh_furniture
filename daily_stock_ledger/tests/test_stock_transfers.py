# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import date

from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestStockTransfers(DailyStockLedgerCase):
    """Section 3.2: Internal Transfer net-effect rules."""

    def setUp(self):
        super().setUp()
        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 50,
            self.wh_doh.in_type_id, date='2026-10-01 08:00:00',
        )

    def _transfer_doh_to_lusail(self, qty=20):
        return self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.wh_lusail.lot_stock_id.id, qty,
            self.wh_doh.int_type_id, date='2026-10-05 08:00:00',
        )

    def _report(self, warehouse_ids):
        report = self.env['daily.stock.report'].create({
            'date_from': date(2026, 10, 1), 'date_to': date(2026, 10, 10),
            'breakdown': 'whole', 'warehouse_ids': [(6, 0, warehouse_ids)],
            'company_id': self.company.id,
        })
        report.action_refresh()
        return report

    def test_transfer_outside_selected_scope_is_outgoing(self):
        """Only DOH selected: the transfer to Lusail must leave DOH's scope,
        i.e. net -20."""
        self._transfer_doh_to_lusail(20)
        report = self._report([self.wh_doh.id])
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(line.net_transfer_qty, -20.0)
        self.assertEqual(line.closing_qty, 30.0)

    def test_transfer_into_selected_scope_is_incoming(self):
        """Only Lusail selected: net +20."""
        self._transfer_doh_to_lusail(20)
        report = self._report([self.wh_lusail.id])
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(line.net_transfer_qty, 20.0)
        self.assertEqual(line.closing_qty, 20.0)

    def test_transfer_between_selected_warehouses_nets_zero(self):
        """Check H / Check E: both warehouses selected together -> the
        transfer must not change the consolidated total, and the sum of
        the two per-warehouse closings must equal the consolidated closing."""
        self._transfer_doh_to_lusail(20)
        consolidated = self._report([self.wh_doh.id, self.wh_lusail.id])
        consolidated_line = consolidated.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(sum(consolidated_line.mapped('net_transfer_qty')), 0.0)
        self.assertEqual(sum(consolidated_line.mapped('closing_qty')), 50.0)

        doh_only = self._report([self.wh_doh.id])
        lusail_only = self._report([self.wh_lusail.id])
        doh_closing = doh_only.line_ids.filtered(lambda l: l.product_id == self.product_a).closing_qty
        lusail_closing = lusail_only.line_ids.filtered(lambda l: l.product_id == self.product_a).closing_qty
        self.assertEqual(doh_closing + lusail_closing, 50.0)
