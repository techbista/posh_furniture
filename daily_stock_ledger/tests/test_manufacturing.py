# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import datetime

from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestManufacturing(DailyStockLedgerCase):
    """Manufacturing classification is driven purely by the 'production'
    location usage (see stock_movement_engine._classify_signed_entries), so
    it works identically whether or not the Manufacturing (mrp) app is
    installed - section 9 'Manufacturing integration must remain optional'.
    """

    def setUp(self):
        super().setUp()
        self.production_loc = self.env['stock.location'].create({
            'name': 'Test Production', 'usage': 'production', 'company_id': self.company.id,
        })
        self.scope_ids = self.engine._get_reporting_scope_location_ids([self.wh_doh.id], [], self.company)

    def test_manufacturing_consumption_is_outgoing(self):
        self._do_move(self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 30, self.wh_doh.in_type_id)
        self._do_move(
            self.product_a, self.wh_doh.lot_stock_id.id, self.production_loc.id, 6, self.wh_doh.int_type_id,
        )
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        consumption = [r for r in rows if r['code'] == 'manufacturing_out']
        self.assertEqual(len(consumption), 1)
        self.assertEqual(consumption[0]['qty'], -6)

    def test_manufacturing_production_is_incoming(self):
        self._do_move(
            self.product_a, self.production_loc.id, self.wh_doh.lot_stock_id.id, 6, self.wh_doh.in_type_id,
        )
        rows = self.engine._fetch_signed_move_rows(
            self.company.id, self.scope_ids, datetime(2000, 1, 1), datetime(2100, 1, 1),
        )
        production = [r for r in rows if r['code'] == 'manufacturing_in']
        self.assertEqual(len(production), 1)
        self.assertEqual(production[0]['qty'], 6)
