# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from odoo import fields, models


class DailyStockReportLine(models.Model):
    """Persistent, calculated result row of a Daily Stock Report
    (MASTER IMPLEMENTATION REQUIREMENTS, section 9.2).

    Lines are produced exclusively by ``daily.stock.report.action_refresh``
    through the shared ``stock.movement.engine``; they are never manually
    editable (section 10.3).
    """
    _name = 'daily.stock.report.line'
    _description = 'Daily Stock Report Line'
    _order = 'date, location_id, product_id, id'

    report_id = fields.Many2one('daily.stock.report', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='report_id.company_id', store=True)
    date = fields.Date(string='Date', help='Empty for Whole Period rows.')
    product_id = fields.Many2one('product.product', required=True, index=True)
    category_id = fields.Many2one(related='product_id.categ_id', store=True, string='Product Category')
    location_id = fields.Many2one('stock.location', required=True, index=True, string='Location')
    warehouse_id = fields.Many2one(related='location_id.warehouse_id', store=True)
    operation_id = fields.Many2one(
        'stock.picking', string='Operation', index=True,
        help='The inventory operation (stock.picking) this row is for. Only set in Day by Day '
             'reports: each distinct operation on a given day gets its own row instead of being '
             'folded into one daily total, for full traceability. Movements with no operation '
             'document (scrap, inventory adjustments, manufacturing) are grouped together per '
             'day and leave this empty. Always empty on Whole Period rows, which stay '
             'aggregated per product as required by the report.',
    )

    opening_qty = fields.Float(string='Opening Stock', digits='Product Unit')
    vendor_receipt_qty = fields.Float(string='From Vendors', digits='Product Unit')
    customer_return_qty = fields.Float(string='Customer Returns', digits='Product Unit')
    customer_delivery_qty = fields.Float(string='To Customers', digits='Product Unit')
    vendor_return_qty = fields.Float(string='Vendor Returns', digits='Product Unit')
    adjustment_in_qty = fields.Float(string='Adjustment In', digits='Product Unit')
    adjustment_out_qty = fields.Float(string='Adjustment Out', digits='Product Unit')
    scrap_qty = fields.Float(string='Scrap', digits='Product Unit')
    transfer_in_qty = fields.Float(string='Transfer In', digits='Product Unit')
    transfer_out_qty = fields.Float(string='Transfer Out', digits='Product Unit')
    net_transfer_qty = fields.Float(string='Net Transfer', digits='Product Unit')
    manufacturing_in_qty = fields.Float(string='Manufacturing In', digits='Product Unit')
    manufacturing_out_qty = fields.Float(string='Manufacturing Out', digits='Product Unit')
    other_in_qty = fields.Float(string='Other In', digits='Product Unit')
    other_out_qty = fields.Float(string='Other Out', digits='Product Unit')
    manufacturing_other_qty = fields.Float(
        string='Manufacturing / Other', digits='Product Unit',
        help='manufacturing_in + other_in - manufacturing_out - other_out, shown as the single '
             '"Manufacturing / Other" column required by the report layout.',
    )
    closing_qty = fields.Float(string='Closing Stock', digits='Product Unit')
    uom_id = fields.Many2one('uom.uom', string='UoM')
    movement_status = fields.Selection(
        [('fast', 'Fast-Moving'), ('slow', 'Slow-Moving'), ('non_moving', 'Non-Moving')],
        string='Movement Classification',
    )

    net_adjustment_qty = fields.Float(
        string='Net Adjustments', digits='Product Unit', compute='_compute_net_adjustment', store=True,
    )

    def _compute_net_adjustment(self):
        for line in self:
            line.net_adjustment_qty = line.adjustment_in_qty - line.adjustment_out_qty

    _report_line_uniq = models.Constraint(
        'unique(report_id, date, product_id, location_id, operation_id)',
        'A report cannot contain duplicate rows for the same date, product, location and operation.',
    )
