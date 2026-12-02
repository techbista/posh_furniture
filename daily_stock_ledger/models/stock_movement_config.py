# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from datetime import timedelta

from odoo import api, fields, models


class StockMovementConfig(models.Model):
    """Company-specific Fast/Slow/Non-Moving classification settings
    (MASTER IMPLEMENTATION REQUIREMENTS, section 3.3 and 6.2).

    Thresholds are never hardcoded: every report that shows a movement
    classification reads it from here.
    """
    _name = 'stock.movement.config'
    _description = 'Stock Movement Classification Configuration'
    _rec_name = 'company_id'

    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company, index=True,
    )
    evaluation_days = fields.Integer(
        string='Evaluation Period (days)', default=30, required=True,
        help='Rolling window, counted back from today, used to classify products as '
             'Fast/Slow/Non-Moving.',
    )
    movement_basis = fields.Selection(
        [('quantity', 'Outgoing Quantity'), ('transaction_count', 'Transaction Count')],
        string='Movement Basis', default='quantity', required=True,
    )
    threshold_operator = fields.Selection(
        [('gte', '>='), ('gt', '>')],
        string='Threshold Comparison', default='gte', required=True,
    )
    fast_threshold = fields.Float(
        string='Fast-Moving Threshold', default=50.0, required=True,
        help='A product reaches Fast-Moving once its qualifying outgoing activity in the '
             'evaluation period meets or exceeds this value.',
    )
    slow_threshold = fields.Float(
        string='Slow-Moving Threshold', default=1.0, required=True,
        help='A product below the fast threshold but at or above this value is Slow-Moving.',
    )
    inactivity_days = fields.Integer(
        string='Non-Moving Inactivity Period (days)', default=60, required=True,
        help='A product with no qualifying outgoing activity for at least this many days is '
             'Non-Moving.',
    )
    include_manufacturing = fields.Boolean(
        string='Include Manufacturing Consumption', default=True,
        help='Count manufacturing_out (raw material consumption) as outgoing activity.',
    )
    include_internal_transfer = fields.Boolean(
        string='Include Internal Transfers', default=False,
        help='Count transfer_out as outgoing activity. Disabled by default: moving stock '
             'between locations is usually not a sales/consumption signal.',
    )
    active = fields.Boolean(default=True)

    _company_uniq = models.Constraint(
        'unique(company_id)', 'Only one classification configuration is allowed per company.',
    )

    @api.model
    def _get_for_company(self, company):
        config = self.search([('company_id', '=', company.id)], limit=1)
        if not config:
            config = self.create({'company_id': company.id})
        return config

    def _outgoing_codes(self):
        self.ensure_one()
        codes = ['customer_delivery', 'vendor_return', 'scrap', 'adjustment_out', 'other_out']
        if self.include_manufacturing:
            codes.append('manufacturing_out')
        if self.include_internal_transfer:
            codes.append('transfer_out')
        return codes

    def _classify_products(self, product_ids, company):
        """Return {product_id: 'fast'|'slow'|'non_moving'} using this
        config's rolling evaluation window, independent of any report's own
        date range (section 3.3)."""
        self.ensure_one()
        if not product_ids:
            return {}
        today = fields.Date.context_today(self)
        start_eval = today - timedelta(days=self.evaluation_days)
        start_inactivity = today - timedelta(days=self.inactivity_days)

        engine = self.env['stock.movement.engine']
        scope_ids = self.env['stock.location'].search([
            ('company_id', '=', company.id), ('usage', '=', 'internal'),
        ]).ids
        if not scope_ids:
            return {pid: 'non_moving' for pid in product_ids}

        start_dt, end_dt = engine._resolve_period_boundaries(start_eval, today, self.env.user.tz or 'UTC')
        rows = engine._fetch_signed_move_rows(company.id, scope_ids, start_dt, end_dt, product_ids)
        outgoing_codes = set(self._outgoing_codes())

        activity = {}
        last_activity_date = {}
        for row in rows:
            if row['code'] not in outgoing_codes:
                continue
            pid = row['product_id']
            if self.movement_basis == 'transaction_count':
                activity[pid] = activity.get(pid, 0) + 1
            else:
                activity[pid] = activity.get(pid, 0.0) + abs(row['qty'])
            row_date = row['date'].date() if hasattr(row['date'], 'date') else row['date']
            if pid not in last_activity_date or row_date > last_activity_date[pid]:
                last_activity_date[pid] = row_date

        result = {}
        for pid in product_ids:
            value = activity.get(pid, 0.0)
            last_date = last_activity_date.get(pid)
            if last_date is None or last_date < start_inactivity:
                result[pid] = 'non_moving'
            elif (value >= self.fast_threshold) if self.threshold_operator == 'gte' else (value > self.fast_threshold):
                result[pid] = 'fast'
            elif (value >= self.slow_threshold) if self.threshold_operator == 'gte' else (value > self.slow_threshold):
                result[pid] = 'slow'
            else:
                result[pid] = 'non_moving'
        return result
