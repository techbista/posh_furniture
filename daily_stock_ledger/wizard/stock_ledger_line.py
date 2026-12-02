# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from odoo import fields, models


class StockLedgerLine(models.TransientModel):
    """One row of a generated Stock Ledger (MASTER IMPLEMENTATION
    REQUIREMENTS, section 8.2). Transient: a ledger is a point-in-time
    query result, not a document to keep forever (section 9.5)."""
    _name = 'stock.ledger.line'
    _description = 'Stock Ledger Line'
    _order = 'wizard_id, sequence'

    wizard_id = fields.Many2one('stock.ledger.wizard', required=True, ondelete='cascade')
    sequence = fields.Integer(index=True)
    product_id = fields.Many2one('product.product', string='Product')
    date = fields.Date(string='Date')
    transaction_type = fields.Selection(
        [('opening', 'Opening Balance'),
         ('scrap', 'Scrap'),
         ('adjustment_in', 'Adjustment In'), ('adjustment_out', 'Adjustment Out'),
         ('manufacturing_in', 'Manufacturing In'), ('manufacturing_out', 'Manufacturing Out'),
         ('vendor_receipt', 'Vendor Receipt'), ('customer_return', 'Customer Return'),
         ('customer_delivery', 'Customer Delivery'), ('vendor_return', 'Vendor Return'),
         ('transfer_in', 'Transfer In'), ('transfer_out', 'Transfer Out'),
         ('other_in', 'Other In'), ('other_out', 'Other Out')],
        string='Transaction Type',
    )
    partner_id = fields.Many2one('res.partner', string='Partner')
    picking_id = fields.Many2one('stock.picking', string='Document')
    move_id = fields.Many2one('stock.move', string='Stock Move')
    scrap_id = fields.Many2one('stock.scrap', string='Scrap Order')
    lot_id = fields.Many2one('stock.lot', string='Lot/Serial')
    location_id = fields.Many2one('stock.location', string='Source Location')
    location_dest_id = fields.Many2one('stock.location', string='Destination Location')
    qty_in = fields.Float(string='Qty In', digits='Product Unit')
    qty_out = fields.Float(string='Qty Out', digits='Product Unit')
    running_balance = fields.Float(string='Running Balance', digits='Product Unit')
    responsible_user_id = fields.Many2one('res.users', string='Responsible User')
    uom_id = fields.Many2one('uom.uom', string='UoM')

    def action_open_document(self):
        """Drill-down navigation (section 8.6)."""
        self.ensure_one()
        if self.scrap_id:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'stock.scrap',
                'res_id': self.scrap_id.id, 'view_mode': 'form', 'target': 'current',
            }
        if self.picking_id:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'stock.picking',
                'res_id': self.picking_id.id, 'view_mode': 'form', 'target': 'current',
            }
        if self.move_id:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'stock.move',
                'res_id': self.move_id.id, 'view_mode': 'form', 'target': 'current',
            }
        return False
