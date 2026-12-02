# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from odoo.tests.common import TransactionCase


class DailyStockLedgerCase(TransactionCase):
    """Shared fixtures: two warehouses (DOH, Lusail), three products
    (plain / lot-tracked / serial-tracked) and a helper to push a
    completed stock.move through the normal confirm/assign/done flow, so
    every test exercises the real Odoo stock engine rather than poking
    state fields directly."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        cls.wh_doh = cls.env['stock.warehouse'].create({'name': 'DOH Warehouse', 'code': 'DOH'})
        cls.wh_lusail = cls.env['stock.warehouse'].create({'name': 'Lusail Warehouse', 'code': 'LUS'})

        cls.supplier_loc = cls.env.ref('stock.stock_location_suppliers')
        cls.customer_loc = cls.env.ref('stock.stock_location_customers')

        uom_unit = cls.env.ref('uom.product_uom_unit')
        cls.product_a = cls.env['product.product'].create({
            'name': 'Product A (plain)', 'is_storable': True, 'uom_id': uom_unit.id,
        })
        cls.product_b = cls.env['product.product'].create({
            'name': 'Product B (lot tracked)', 'is_storable': True, 'uom_id': uom_unit.id,
            'tracking': 'lot',
        })
        cls.product_c = cls.env['product.product'].create({
            'name': 'Product C (serial tracked)', 'is_storable': True, 'uom_id': uom_unit.id,
            'tracking': 'serial',
        })

        cls.engine = cls.env['stock.movement.engine']

    def _make_lot(self, product, name):
        return self.env['stock.lot'].create({
            'name': name, 'product_id': product.id, 'company_id': self.company.id,
        })

    def _do_move(self, product, location_id, location_dest_id, qty, picking_type,
                 date=None, lot=None, is_inventory=False, company=None, picking=None):
        """Create and validate one completed stock.move, returns it.

        When ``picking_type`` is given and ``picking`` is not, a real
        stock.picking is created and the move attached to it - matching how
        a real inventory operation works, and giving the move a genuine
        ``picking_id`` for the Daily Stock Report's Operation field. Pass
        an existing ``picking`` to add a second move to the same operation.
        """
        company = company or (picking_type.company_id if picking_type else self.company)
        if picking_type and picking is None:
            picking = self.env['stock.picking'].create({
                'picking_type_id': picking_type.id,
                'location_id': location_id,
                'location_dest_id': location_dest_id,
                'company_id': company.id,
            })
        move = self.env['stock.move'].create({
            'product_id': product.id,
            'product_uom_qty': qty,
            'product_uom': product.uom_id.id,
            'location_id': location_id,
            'location_dest_id': location_dest_id,
            'company_id': company.id,
            'picking_type_id': picking_type.id if picking_type else False,
            'picking_id': picking.id if picking else False,
            'is_inventory': is_inventory,
        })
        move._action_confirm()
        move._action_assign()
        if product.tracking != 'none' and lot:
            if not move.move_line_ids:
                move.move_line_ids = [(0, 0, {
                    'product_id': product.id,
                    'location_id': location_id,
                    'location_dest_id': location_dest_id,
                    'company_id': self.company.id,
                    'product_uom_id': product.uom_id.id,
                })]
            move.move_line_ids.write({'lot_id': lot.id, 'quantity': qty, 'picked': True})
        else:
            move.quantity = qty
            move.picked = True
        move._action_done()
        if date:
            self.env.flush_all()
            self.env.cr.execute(
                'UPDATE stock_move_line SET date = %s WHERE move_id = %s', (date, move.id),
            )
            self.env.cr.execute('UPDATE stock_move SET date = %s WHERE id = %s', (date, move.id))
            self.env.invalidate_all()
        return move

    def _scrap(self, product, location_id, qty, date=None, company=None):
        company = company or self.company
        scrap = self.env['stock.scrap'].create({
            'product_id': product.id,
            'location_id': location_id,
            'scrap_qty': qty,
            'company_id': company.id,
        })
        scrap.action_validate()
        if date:
            self.env.flush_all()
            self.env.cr.execute(
                'UPDATE stock_move_line SET date = %s WHERE move_id = %s', (date, scrap.move_ids.id),
            )
            self.env.cr.execute('UPDATE stock_move SET date = %s WHERE id = %s', (date, scrap.move_ids.id))
            self.env.invalidate_all()
        return scrap
