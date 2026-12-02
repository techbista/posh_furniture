# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import datetime, timedelta

from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestStockMovementEngine(DailyStockLedgerCase):

    def setUp(self):
        super().setUp()
        self.scope_ids = self.engine._get_reporting_scope_location_ids(
            [self.wh_doh.id], [], self.company,
        )

    def test_vendor_receipt_classification(self):
        """Check 1: a move from Vendor Location into DOH is a vendor_receipt
        and signs positive."""
        self._do_move(self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 10, self.wh_doh.in_type_id)
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        codes = {r['code'] for r in rows}
        self.assertIn('vendor_receipt', codes)
        self.assertEqual(sum(r['qty'] for r in rows if r['code'] == 'vendor_receipt'), 10)

    def test_customer_delivery_classification(self):
        self._do_move(self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 10, self.wh_doh.in_type_id)
        self._do_move(self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 4, self.wh_doh.out_type_id)
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        delivery = [r for r in rows if r['code'] == 'customer_delivery']
        self.assertEqual(len(delivery), 1)
        self.assertEqual(delivery[0]['qty'], -4)

    def test_scrap_is_separate_from_adjustment(self):
        """Check G: scrap must be classified as 'scrap', never as an
        adjustment, even though both move stock to a virtual 'inventory'
        usage location."""
        self._do_move(self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 20, self.wh_doh.in_type_id)
        self._scrap(self.product_a, self.wh_doh.lot_stock_id.id, 3)
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        scrap_rows = [r for r in rows if r['code'] == 'scrap']
        adjustment_rows = [r for r in rows if r['code'].startswith('adjustment')]
        self.assertEqual(len(scrap_rows), 1)
        self.assertEqual(scrap_rows[0]['qty'], -3)
        self.assertFalse(adjustment_rows)

    def test_internal_transfer_both_sides_in_scope_nets_zero(self):
        """Section 3.2 / Check H: a transfer between two locations inside
        the same consolidated scope must net to zero when summed."""
        self._do_move(self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 50, self.wh_doh.in_type_id)
        internal_loc = self.env['stock.location'].create({
            'name': 'DOH Shelf 2', 'location_id': self.wh_doh.lot_stock_id.id, 'usage': 'internal',
        })
        self._do_move(self.product_a, self.wh_doh.lot_stock_id.id, internal_loc.id, 20, self.wh_doh.int_type_id)
        scope_ids = self.engine._get_reporting_scope_location_ids([self.wh_doh.id], [], self.company)
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        transfer_rows = [r for r in rows if r['code'] in ('transfer_in', 'transfer_out')]
        self.assertEqual(sum(r['qty'] for r in transfer_rows), 0)

    def test_inventory_adjustment_in_and_out(self):
        loss_loc = self.env['stock.location'].create({
            'name': 'Test Inventory Loss', 'usage': 'inventory', 'company_id': self.company.id,
        })
        self._do_move(self.product_a, loss_loc.id, self.wh_doh.lot_stock_id.id, 8, None, is_inventory=True)
        self._do_move(self.product_a, self.wh_doh.lot_stock_id.id, loss_loc.id, 3, None, is_inventory=True)
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        adj_in = [r for r in rows if r['code'] == 'adjustment_in']
        adj_out = [r for r in rows if r['code'] == 'adjustment_out']
        self.assertEqual(sum(r['qty'] for r in adj_in), 8)
        self.assertEqual(sum(r['qty'] for r in adj_out), -3)

    def test_reconciliation_check_a(self):
        self._do_move(self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 100, self.wh_doh.in_type_id)
        self._do_move(self.product_a, self.wh_doh.lot_stock_id.id, self.customer_loc.id, 30, self.wh_doh.out_type_id)
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        totals = {}
        for row in rows:
            totals[row['code']] = totals.get(row['code'], 0.0) + row['qty']
        columns = self.engine._build_report_columns(totals)
        closing = 70.0
        result = self.engine._validate_reconciliation(0.0, columns, closing)
        self.assertTrue(result['ok'], result)
