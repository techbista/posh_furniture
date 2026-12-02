# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import date

from odoo.tests import tagged

from .common import DailyStockLedgerCase


@tagged('post_install', '-at_install')
class TestMultiCompany(DailyStockLedgerCase):
    """Section 15: never combine quantities from separate companies."""

    def test_second_company_warehouse_is_isolated(self):
        company_2 = self.env['res.company'].create({'name': 'Second Co'})
        wh2 = self.env['stock.warehouse'].create({'name': 'Co2 WH', 'code': 'CO2', 'company_id': company_2.id})

        self._do_move(
            self.product_a, self.supplier_loc.id, self.wh_doh.lot_stock_id.id, 40,
            self.wh_doh.in_type_id, date='2026-10-01 08:00:00',
        )
        self._do_move(
            self.product_a, self.env.ref('stock.stock_location_suppliers').id, wh2.lot_stock_id.id, 999,
            wh2.in_type_id, date='2026-10-01 08:00:00',
        )

        report = self.env['daily.stock.report'].create({
            'date_from': date(2026, 10, 1), 'date_to': date(2026, 10, 10),
            'breakdown': 'whole', 'warehouse_ids': [(6, 0, [self.wh_doh.id])],
            'company_id': self.company.id,
        })
        report.action_refresh()
        line = report.line_ids.filtered(lambda l: l.product_id == self.product_a)
        self.assertEqual(line.closing_qty, 40.0, "company 2's movement must never leak into company 1's report")
