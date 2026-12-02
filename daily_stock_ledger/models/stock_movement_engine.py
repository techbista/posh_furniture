# Part of Techbista's Daily Stock Report & Stock Ledger module.
# License LGPL-3

from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, models

# Signed-quantity classification codes, in the mandatory priority order
# (see MASTER IMPLEMENTATION REQUIREMENTS, section 6.1):
#   1 Scrap, 2 Adjustment, 3 Manufacturing, 4 Vendor Receipt, 5 Customer
#   Return, 6 Customer Delivery, 7 Vendor Return, 8 Internal Transfer, 9 Other.
# "In" codes increase the bucket location's stock, "out" codes decrease it.
IN_CODES = (
    'adjustment_in', 'vendor_receipt', 'customer_return',
    'manufacturing_in', 'transfer_in', 'other_in',
)
OUT_CODES = (
    'scrap', 'adjustment_out', 'manufacturing_out',
    'customer_delivery', 'vendor_return', 'transfer_out', 'other_out',
)
ALL_CODES = IN_CODES + OUT_CODES

# Mapping of classification code -> stored column name on daily.stock.report.line
CODE_TO_FIELD = {code: '%s_qty' % code for code in ALL_CODES}

# Columns exposed to the Stock Ledger "Transaction Type" filter / labels.
TRANSACTION_TYPE_LABELS = {
    'opening': 'Opening Balance',
    'scrap': 'Scrap',
    'adjustment_in': 'Adjustment In',
    'adjustment_out': 'Adjustment Out',
    'manufacturing_in': 'Manufacturing In',
    'manufacturing_out': 'Manufacturing Out',
    'vendor_receipt': 'Vendor Receipt',
    'customer_return': 'Customer Return',
    'customer_delivery': 'Customer Delivery',
    'vendor_return': 'Vendor Return',
    'transfer_in': 'Transfer In',
    'transfer_out': 'Transfer Out',
    'other_in': 'Other In',
    'other_out': 'Other Out',
}


class StockMovementEngine(models.AbstractModel):
    """Single shared calculation engine for every stock history report.

    Nothing outside this class is allowed to compute historical opening,
    closing, classification or signed quantities: the Daily Stock Report,
    the Stock Ledger, the PDF reports and the Excel export all call into
    this engine so that the numbers are always consistent with each other
    (see MASTER IMPLEMENTATION REQUIREMENTS, section 7).
    """
    _name = 'stock.movement.engine'
    _description = 'Historical Stock Calculation Engine'

    # ------------------------------------------------------------------
    # Reporting scope resolution (section 7.3)
    # ------------------------------------------------------------------
    @api.model
    def _get_reporting_scope_location_ids(self, warehouse_ids=None, location_ids=None, company=None):
        """Return the de-duplicated set of internal ``stock.location`` ids
        that make up the reporting scope.

        Warehouses contribute all internal descendants of their view
        location; explicitly selected locations contribute themselves and
        their internal descendants. Transit locations are never included
        (section 7.3 "Transit policy"): a move into transit is treated as
        leaving the scope, a move out of transit as entering it, exactly
        like any other external movement.
        """
        Location = self.env['stock.location']
        location_ids = location_ids or []
        warehouse_ids = warehouse_ids or []
        domain_company = [('company_id', '=', company.id)] if company else []

        root_ids = set()
        if warehouse_ids:
            warehouses = self.env['stock.warehouse'].browse(warehouse_ids)
            root_ids.update(warehouses.mapped('view_location_id').ids)
        if location_ids:
            root_ids.update(location_ids)

        if not root_ids:
            return set()

        scope_locations = Location.with_context(active_test=False).search(
            [('id', 'child_of', list(root_ids)), ('usage', '=', 'internal')] + domain_company
        )
        # Explicitly selected internal locations are always included even if a
        # 'child_of' quirk on a leaf location would otherwise exclude it.
        selected_internal = Location.browse(location_ids).filtered(lambda l: l.usage == 'internal')
        return set(scope_locations.ids) | set(selected_internal.ids)

    # ------------------------------------------------------------------
    # Timezone-aware date boundaries (section 7.5)
    # ------------------------------------------------------------------
    @api.model
    def _local_day_bounds_utc(self, local_date, tz_name):
        """Half-open [start, end) UTC datetime bounds for one local calendar day."""
        tz = pytz.timezone(tz_name or 'UTC')
        start_local = tz.localize(datetime.combine(local_date, time.min))
        end_local = start_local + timedelta(days=1)
        return (start_local.astimezone(pytz.UTC).replace(tzinfo=None),
                end_local.astimezone(pytz.UTC).replace(tzinfo=None))

    @api.model
    def _resolve_period_boundaries(self, date_from, date_to, tz_name):
        """Half-open [start_dt, end_dt) UTC bounds covering date_from..date_to inclusive."""
        start_dt, _ = self._local_day_bounds_utc(date_from, tz_name)
        _, end_dt = self._local_day_bounds_utc(date_to, tz_name)
        return start_dt, end_dt

    @api.model
    def _utc_to_local_date(self, dt, tz_name):
        tz = pytz.timezone(tz_name or 'UTC')
        if dt.tzinfo is None:
            dt = pytz.UTC.localize(dt)
        return dt.astimezone(tz).date()

    # ------------------------------------------------------------------
    # Movement classification (section 6)
    # ------------------------------------------------------------------
    @api.model
    def _classify_signed_entries(self, qty, src_usage, dst_usage, scrap, is_inventory, src_in, dst_in):
        """Return a list of (bucket_side, classification_code, signed_qty).

        bucket_side is 'src' or 'dst': which side of the move the entry is
        attributed to. A move with both locations in scope yields two
        entries (transfer_out at the source, transfer_in at the
        destination) so that summing locations that are both in scope
        nets to zero automatically (section 3.2).
        """
        if not src_in and not dst_in:
            return []

        if src_in and dst_in:
            if scrap:
                # Defensive: scrap locations are not internal in stock Odoo,
                # but a customised scrap location could be. Still outgoing.
                return [('src', 'scrap', -qty)]
            return [('src', 'transfer_out', -qty), ('dst', 'transfer_in', qty)]

        if src_in and not dst_in:
            if scrap:
                code = 'scrap'
            elif is_inventory:
                code = 'adjustment_out'
            elif dst_usage == 'customer':
                code = 'customer_delivery'
            elif dst_usage == 'supplier':
                code = 'vendor_return'
            elif dst_usage == 'production':
                code = 'manufacturing_out'
            elif dst_usage == 'internal':
                # Internal location, just outside this report's scope (e.g.
                # another warehouse): still an internal transfer, not "other".
                code = 'transfer_out'
            else:
                code = 'other_out'
            return [('src', code, -qty)]

        # dst_in and not src_in
        if is_inventory:
            code = 'adjustment_in'
        elif src_usage == 'supplier':
            code = 'vendor_receipt'
        elif src_usage == 'customer':
            code = 'customer_return'
        elif src_usage == 'production':
            code = 'manufacturing_in'
        elif src_usage == 'internal':
            code = 'transfer_in'
        else:
            code = 'other_in'
        return [('dst', code, qty)]

    # ------------------------------------------------------------------
    # Raw movement fetch (section 7.1, 7.6 - batched, aggregated SQL)
    # ------------------------------------------------------------------
    @api.model
    def _fetch_signed_move_rows(self, company_id, scope_location_ids, start_dt, end_dt,
                                 product_ids=None, lot_ids=None):
        """Fetch every completed stock.move.line relevant to the scope in
        [start_dt, end_dt) and return one signed, classified row per side
        of the move that falls inside the scope.

        Each row: dict(date=datetime, product_id, lot_id, bucket_location_id,
                        code, qty, move_line_id, move_id, picking_id,
                        partner_id, reference, company_id).
        """
        if not scope_location_ids:
            return []
        scope_list = list(scope_location_ids)

        # This method reads stock_move_line/stock_move with raw SQL for
        # performance (section 7.6); flush first so it sees writes the ORM
        # is still holding in its cache (e.g. a move just marked 'done' in
        # the same transaction).
        self.env.flush_all()

        where = [
            "sml.state = 'done'",
            "sml.company_id = %s",
            "sml.date >= %s",
            "sml.date < %s",
            "(sml.location_id = ANY(%s) OR sml.location_dest_id = ANY(%s))",
        ]
        params = [company_id, start_dt, end_dt, scope_list, scope_list]

        if product_ids:
            where.append("sml.product_id = ANY(%s)")
            params.append(list(product_ids))
        if lot_ids:
            where.append("sml.lot_id = ANY(%s)")
            params.append(list(lot_ids))

        query = """
            SELECT
                sml.id AS move_line_id,
                sml.move_id AS move_id,
                sml.date AS date,
                sml.product_id AS product_id,
                sml.lot_id AS lot_id,
                sml.quantity_product_uom AS qty,
                sml.location_id AS location_id,
                sml.location_dest_id AS location_dest_id,
                sml.picking_id AS picking_id,
                sm.scrap_id AS scrap_id,
                sm.is_inventory AS is_inventory,
                sm.partner_id AS partner_id,
                sm.reference AS reference,
                sm.create_uid AS create_uid,
                loc_src.usage AS src_usage,
                loc_dst.usage AS dst_usage
            FROM stock_move_line sml
            JOIN stock_move sm ON sm.id = sml.move_id
            JOIN stock_location loc_src ON loc_src.id = sml.location_id
            JOIN stock_location loc_dst ON loc_dst.id = sml.location_dest_id
            WHERE %s
            ORDER BY sml.date, sml.id
        """ % ' AND '.join(where)

        self.env.cr.execute(query, params)
        rows = self.env.cr.dictfetchall()

        scope_set = set(scope_list)
        signed_rows = []
        for row in rows:
            src_in = row['location_id'] in scope_set
            dst_in = row['location_dest_id'] in scope_set
            entries = self._classify_signed_entries(
                row['qty'], row['src_usage'], row['dst_usage'],
                bool(row['scrap_id']), bool(row['is_inventory']), src_in, dst_in,
            )
            for side, code, signed_qty in entries:
                bucket_location_id = row['location_id'] if side == 'src' else row['location_dest_id']
                signed_rows.append({
                    'date': row['date'],
                    'product_id': row['product_id'],
                    'lot_id': row['lot_id'],
                    'bucket_location_id': bucket_location_id,
                    'src_location_id': row['location_id'],
                    'dst_location_id': row['location_dest_id'],
                    'code': code,
                    'qty': signed_qty,
                    'move_line_id': row['move_line_id'],
                    'move_id': row['move_id'],
                    'picking_id': row['picking_id'],
                    'partner_id': row['partner_id'],
                    'reference': row['reference'],
                    'create_uid': row['create_uid'],
                })
        return signed_rows

    # ------------------------------------------------------------------
    # Opening stock (section 7.4)
    # ------------------------------------------------------------------
    @api.model
    def _get_opening_quantities(self, company_id, scope_location_ids, start_dt,
                                 product_ids=None, lot_ids=None,
                                 group_by_location=False, by_lot=False):
        """Historical opening stock at start_dt, computed from completed
        movement history - never from the current stock.quant (section 7.4).

        Returns {key: qty} where key is always headed by product_id, with
        bucket_location_id appended when group_by_location is True and
        lot_id appended when by_lot is True.
        """
        very_old = datetime(2000, 1, 1)
        rows = self._fetch_signed_move_rows(
            company_id, scope_location_ids, very_old, start_dt, product_ids, lot_ids,
        )
        totals = defaultdict(float)
        for row in rows:
            key = (row['product_id'],)
            if group_by_location:
                key += (row['bucket_location_id'],)
            if by_lot:
                key += (row['lot_id'],)
            totals[key] += row['qty']
        return totals

    # ------------------------------------------------------------------
    # Aggregation helpers (section 7.6, 5.4, 5.6, 8)
    # ------------------------------------------------------------------
    @api.model
    def _aggregate_rows(self, rows, group_keys_fn):
        """Aggregate signed rows into per-group column totals.

        group_keys_fn(row) -> hashable group key.
        Returns {group_key: {code: total_qty, ...}}.
        """
        buckets = defaultdict(lambda: defaultdict(float))
        for row in rows:
            buckets[group_keys_fn(row)][row['code']] += row['qty']
        return buckets

    @api.model
    def _build_report_columns(self, column_totals):
        """Turn a {code: signed_qty} dict (as produced by
        _classify_signed_entries, where OUT codes are negative) into the
        full set of stored column values, guaranteeing every classification
        key is present (never silently dropping an unclassified movement -
        section 20).

        Every *_qty column is stored as a positive magnitude (matching the
        report layout, e.g. "Scrap: 3", "To Customers: 30") - the sign only
        exists internally to net transfers and compute closing stock.
        """
        vals = {}
        for code in IN_CODES:
            vals[CODE_TO_FIELD[code]] = column_totals.get(code, 0.0)
        for code in OUT_CODES:
            vals[CODE_TO_FIELD[code]] = -column_totals.get(code, 0.0)
        vals['net_transfer_qty'] = vals['transfer_in_qty'] - vals['transfer_out_qty']
        return vals

    # ------------------------------------------------------------------
    # Reconciliation (section 20)
    # ------------------------------------------------------------------
    @api.model
    def _validate_reconciliation(self, opening_qty, column_values, closing_qty, reference_qty=None, tolerance=1e-4):
        """Check A: closing == opening + net movement.

        ``column_values`` is keyed by the stored field names (as returned
        by ``_build_report_columns`` / a ``daily.stock.report.line``'s
        values), not the raw classification codes. Returns a dict with
        ok=True/False and full diagnostic detail if it fails.
        """
        incoming = sum(column_values.get(CODE_TO_FIELD[c], 0.0) for c in IN_CODES)
        outgoing = sum(column_values.get(CODE_TO_FIELD[c], 0.0) for c in OUT_CODES)
        expected_closing = opening_qty + incoming - outgoing
        ok = abs(expected_closing - closing_qty) <= tolerance
        result = {
            'ok': ok,
            'opening': opening_qty,
            'incoming': incoming,
            'outgoing': outgoing,
            'calculated_closing': expected_closing,
            'reported_closing': closing_qty,
            'difference': expected_closing - closing_qty,
        }
        if reference_qty is not None:
            result['reference_qty'] = reference_qty
            result['reference_difference'] = expected_closing - reference_qty
        return result
