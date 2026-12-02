# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.stock_movement_engine import TRANSACTION_TYPE_LABELS


class StockLedgerWizard(models.TransientModel):
    """Stock Ledger filter + result (MASTER IMPLEMENTATION REQUIREMENTS,
    section 8). Running balance always considers every relevant
    transaction; ``transaction_type`` only controls which rows are
    *displayed* (section 8.5)."""
    _name = 'stock.ledger.wizard'
    _inherit = ['stock.excel.export.mixin']
    _description = 'Stock Ledger'

    date_from = fields.Date(string='Date From', required=True, default=fields.Date.context_today)
    date_to = fields.Date(string='Date To', required=True, default=fields.Date.context_today)
    warehouse_ids = fields.Many2many('stock.warehouse', string='Warehouses')
    location_ids = fields.Many2many(
        'stock.location', string='Locations', domain=[('usage', '=', 'internal')],
    )
    product_ids = fields.Many2many('product.product', string='Products')
    category_ids = fields.Many2many('product.category', string='Product Categories')
    partner_ids = fields.Many2many('res.partner', string='Partners')
    lot_ids = fields.Many2many('stock.lot', string='Lots/Serials')
    transaction_type = fields.Selection(
        [('all', 'All Transactions')] + list(TRANSACTION_TYPE_LABELS.items())[1:],
        string='Transaction Type', default='all', required=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True, default=lambda self: self.env.company,
    )
    line_ids = fields.One2many('stock.ledger.line', 'wizard_id', string='Ledger Lines')

    def _check_header(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise UserError(_('Date From must not exceed Date To.'))
        if not self.warehouse_ids and not self.location_ids:
            raise UserError(_('Select at least one warehouse or location before generating the ledger.'))
        if self.company_id not in self.env.user.company_ids:
            raise UserError(_('You do not have access to company %s.', self.company_id.display_name))

    def _resolve_product_ids(self):
        self.ensure_one()
        product_ids = set(self.product_ids.ids)
        if self.category_ids:
            products = self.env['product.product'].search([('categ_id', 'child_of', self.category_ids.ids)])
            product_ids.update(products.ids)
        return list(product_ids) if product_ids else None

    def action_generate(self):
        self.ensure_one()
        self._check_header()
        engine = self.env['stock.movement.engine']
        scope_ids = engine._get_reporting_scope_location_ids(
            self.warehouse_ids.ids, self.location_ids.ids, self.company_id,
        )
        if not scope_ids:
            raise UserError(_('The selected warehouses/locations do not resolve to any internal location.'))

        tz_name = self.env.user.tz or 'UTC'
        start_dt, end_dt = engine._resolve_period_boundaries(self.date_from, self.date_to, tz_name)
        product_ids = self._resolve_product_ids()
        lot_ids = self.lot_ids.ids or None
        by_lot = bool(lot_ids)

        opening_map = engine._get_opening_quantities(
            self.company_id.id, scope_ids, start_dt, product_ids, lot_ids, by_lot=by_lot,
        )
        rows = engine._fetch_signed_move_rows(
            self.company_id.id, scope_ids, start_dt, end_dt, product_ids, lot_ids,
        )
        if self.partner_ids:
            partner_set = set(self.partner_ids.ids)
            rows = [r for r in rows if r['partner_id'] in partner_set]

        series = defaultdict(list)
        for row in rows:
            key = (row['product_id'], row['lot_id']) if by_lot else (row['product_id'],)
            series[key].append(row)

        products = {p.id: p for p in self.env['product.product'].browse({r[0] for r in series} | {k[0] for k in opening_map})}

        line_vals = []
        seq = 0
        for key in sorted(series.keys() | opening_map.keys(), key=lambda k: k[0]):
            product_id = key[0]
            product = products.get(product_id) or self.env['product.product'].browse(product_id)
            balance = opening_map.get(key, 0.0)
            seq += 1
            line_vals.append((0, 0, {
                'sequence': seq,
                'product_id': product_id,
                'date': self.date_from,
                'transaction_type': 'opening',
                'qty_in': 0.0,
                'qty_out': 0.0,
                'running_balance': balance,
                'uom_id': product.uom_id.id,
                'lot_id': key[1] if by_lot else False,
            }))
            for row in series.get(key, []):
                qty = row['qty']
                balance += qty
                seq += 1
                line_vals.append((0, 0, {
                    'sequence': seq,
                    'product_id': product_id,
                    'date': engine._utc_to_local_date(row['date'], tz_name),
                    'transaction_type': row['code'],
                    'partner_id': row['partner_id'] or False,
                    'picking_id': row['picking_id'] or False,
                    'move_id': row['move_id'] or False,
                    'scrap_id': False,
                    'lot_id': row['lot_id'] or False,
                    'location_id': row['src_location_id'],
                    'location_dest_id': row['dst_location_id'],
                    'qty_in': qty if qty > 0 else 0.0,
                    'qty_out': -qty if qty < 0 else 0.0,
                    'running_balance': balance,
                    'responsible_user_id': row['create_uid'] or False,
                    'uom_id': product.uom_id.id,
                }))

        if self.transaction_type != 'all':
            allowed = {'opening', self.transaction_type}
            line_vals = [(0, 0, vals) for (_cmd, _zero, vals) in line_vals if vals['transaction_type'] in allowed]

        self.line_ids.unlink()
        self.write({'line_ids': line_vals})

        action = self.env['ir.actions.act_window']._for_xml_id('daily_stock_ledger.action_stock_ledger_wizard')
        action['res_id'] = self.id
        action['views'] = [(self.env.ref('daily_stock_ledger.view_stock_ledger_wizard_form').id, 'form')]
        return action

    def action_export_xlsx(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_('Generate the ledger before exporting.'))
        output, workbook, fmt = self._xlsx_new_workbook()

        summary_sheet = workbook.add_worksheet('Summary')
        summary_sheet.set_column(0, 0, 28)
        summary_sheet.set_column(1, 1, 40)
        summary_rows = [
            ('Company', self.company_id.display_name),
            ('Reporting Period', '%s to %s' % (self.date_from, self.date_to)),
            ('Warehouse/Location', ', '.join((self.warehouse_ids.mapped('name') + self.location_ids.mapped('complete_name')) or ['All'])),
            ('Transaction Type', dict(self._fields['transaction_type'].selection).get(self.transaction_type)),
            ('Total Lines', len(self.line_ids)),
        ]
        for i, (label, value) in enumerate(summary_rows):
            summary_sheet.write(i, 0, label, fmt['bold'])
            summary_sheet.write(i, 1, value)

        ledger_sheet = workbook.add_worksheet('Stock Ledger')
        headers = [
            'Date', 'Product', 'Transaction Type', 'Partner', 'Document', 'Lot/Serial',
            'Source Location', 'Destination Location', 'Qty In', 'Qty Out', 'Running Balance', 'UoM',
        ]
        rows = [[
            str(line.date or ''), line.product_id.display_name,
            dict(line._fields['transaction_type'].selection).get(line.transaction_type),
            line.partner_id.display_name, line.picking_id.display_name, line.lot_id.display_name,
            line.location_id.display_name, line.location_dest_id.display_name,
            line.qty_in, line.qty_out, line.running_balance, line.uom_id.name,
        ] for line in self.line_ids]
        self._xlsx_write_table(ledger_sheet, fmt, headers, rows, numeric_cols={8, 9, 10})

        return self._xlsx_finalize(output, workbook, 'Stock_Ledger_%s.xlsx' % self.id)
