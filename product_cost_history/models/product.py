from odoo import api, fields, models

from .product_cost_history import VIEW_GROUPS, technical_origin


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    bk_cost_history_ids = fields.One2many('bk.product.cost.history', 'product_tmpl_id', string='Cost History',
                                          groups=VIEW_GROUPS)

    @api.model_create_multi
    def create(self, vals_list):
        # The cost given on a new template is written on its variants afterwards. The new
        # records are returned without that context, so later changes keep their own source.
        templates = super(ProductTemplate, self.with_context(bk_cost_source='creation')).create(vals_list)
        return templates.with_env(self.env)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    bk_cost_history_ids = fields.One2many('bk.product.cost.history', 'product_id', string='Cost History',
                                          groups=VIEW_GROUPS)

    @api.model_create_multi
    def create(self, vals_list):
        products = super().create(vals_list)
        if not self.env.context.get('bk_cost_no_log'):
            History = self.env['bk.product.cost.history']
            origin = technical_origin()
            History._log([{
                'product_id': product.id,
                'company_id': self.env.company.id,
                'old_cost': product.standard_price,
                'new_cost': product.standard_price,
                'source': 'creation',
                'technical_origin': origin,
            } for product in products if History._cost_changed(0.0, product.standard_price)])
        return products

    def _bk_cost_source(self):
        """Source of a cost write that no known caller labelled. Odoo's own valuation engine
        always marks its own automatic revaluations with ``disable_auto_revaluation`` (Odoo 18
        used ``disable_auto_svl`` for the same purpose; the context key changed with the Odoo 19
        stock_account rewrite - see the module's README), so anything written WITHOUT that flag
        is a genuine user edit or an import, never the stock engine itself."""
        context = self.env.context
        if context.get('bk_cost_source'):
            return context['bk_cost_source']
        if not context.get('disable_auto_revaluation'):
            return 'import' if context.get('import_file') else 'manual'
        return 'other'

    def write(self, vals):
        """Safety net: every change of the cost is logged, whatever changed it. The known
        callers only put the source and the reference in the context."""
        if 'standard_price' not in vals or self.env.context.get('bk_cost_no_log'):
            return super().write(vals)
        # The company dependent cost is read and written in the current company (with_company).
        old_costs = {product.id: product.standard_price for product in self}
        res = super().write(vals)
        History = self.env['bk.product.cost.history']
        source = self._bk_cost_source()
        origin = technical_origin()
        History._log([{
            'product_id': product.id,
            'company_id': self.env.company.id,
            # A new product starts from its first cost, not from zero.
            'old_cost': product.standard_price if source == 'creation' else old_costs[product.id],
            'new_cost': product.standard_price,
            'source': source,
            'reference': self.env.context.get('bk_cost_reference') or False,
            'technical_origin': origin,
        } for product in self if History._cost_changed(old_costs[product.id], product.standard_price)])
        return res

    # Odoo 18's ``_run_fifo_vacuum`` (negative stock compensation) no longer exists in Odoo 19:
    # the engine folds that recompute into the same ``_update_standard_price()`` call it makes
    # for every outgoing fifo/lot-average delivery (see ``stock_move.py`` and the module's
    # README), so there is no separate hook left to single it out as its own 'negative_stock'
    # source any more. Any such automatic recompute this module doesn't otherwise label still
    # reaches history through the ``write()`` safety net below, as 'other'.
