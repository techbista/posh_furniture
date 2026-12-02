from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    gatepass_gate_ids = fields.Many2many(
        'gatepass.gate.config', 'gatepass_gate_res_users_rel', 'user_id', 'gate_id',
        string='Allowed Gates',
        help="Gate Staff only see gate passes of these gates. "
             "Leave empty to see the passes of every gate of the allowed companies.")
