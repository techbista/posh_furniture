from collections import defaultdict

from odoo import models

from .product_cost_history import technical_origin


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _action_done(self, cancel_backorder=False):
        """One history line per product and company touched by this batch, from the cost
        before it ran to the cost after it (Odoo 19 updates ``standard_price`` through
        ``product.product._update_standard_price()``, called from several places inside
        ``_action_done``/``_set_value`` rather than through one dedicated hook like Odoo 18's
        ``product_price_update_before_done``/``_product_price_update_after_done``/
        ``_run_fifo_vacuum``, which no longer exist - see the module's README for what this
        means for the Source classification).
        """
        if self.env.context.get('bk_cost_no_log'):
            return super(StockMove, self.with_context(bk_cost_done_move_ids=tuple(self.ids)))._action_done(
                cancel_backorder=cancel_backorder)

        Product = self.env['product.product']
        keys = {(move.company_id.id, move.product_id.id) for move in self}
        old_costs = {key: Product.browse(key[1]).with_company(key[0]).standard_price for key in keys}

        # bk_cost_no_log: _update_standard_price() writes standard_price through the same
        # product.write() the module's safety net watches - this call logs the net change
        # itself (with a specific source), so the safety net must not log it a second time.
        res = super(StockMove, self.with_context(
            bk_cost_done_move_ids=tuple(self.ids), bk_cost_no_log=True,
        ))._action_done(cancel_backorder=cancel_backorder)

        moves_by_key = defaultdict(lambda: self.browse())
        for move in self.exists():
            moves_by_key[(move.company_id.id, move.product_id.id)] |= move

        History = self.env['bk.product.cost.history']
        origin = technical_origin()
        values_list = []
        for key, moves in moves_by_key.items():
            company_id, product_id = key
            product = Product.browse(product_id).with_company(company_id)
            new_cost = product.standard_price
            old_cost = old_costs[key]
            if not History._cost_changed(old_cost, new_cost):
                continue
            incoming = moves.filtered(lambda m: m.is_in or m.is_dropship)
            if incoming:
                source = 'customer_return' if any(incoming.mapped('origin_returned_move_id')) else 'receipt'
                reference_moves, quantity = incoming, sum(
                    line.quantity_product_uom for move in incoming for line in move._get_in_move_lines())
            else:
                # Outgoing fifo/lot-average moves recompute standard_price to reflect the fifo
                # stack (section covering both a plain lot-valuated delivery and what Odoo 18
                # called "negative stock compensation" - the new engine does not expose a way
                # to tell those two apart any more, see README).
                source, reference_moves, quantity = 'lot_delivery', moves, False
            values_list.append({
                'product_id': product_id,
                'company_id': company_id,
                'old_cost': old_cost,
                'new_cost': new_cost,
                'source': source,
                'reference': ', '.join(sorted(set(reference_moves.mapped('picking_id.name')))) or (
                    reference_moves[:1].reference or False),
                'quantity': quantity,
                'technical_origin': origin,
            })
        History._log(values_list)
        return res
