from odoo import api, fields, models


class GateConfig(models.Model):
    _name = 'gatepass.gate.config'
    _description = 'Gate Configuration'
    _order = 'gate_number'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    gate_number = fields.Char(string='Gate Number', required=True, tracking=True)
    name = fields.Char(string='Gate Name', required=True, tracking=True)
    location = fields.Selection([
        ('north', 'North'),
        ('south', 'South'),
        ('east', 'East'),
        ('west', 'West'),
    ], string='Gate Location', tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company,
        help="Leave empty to share this gate with all companies.")
    gate_incharge_ids = fields.Many2many(
        'res.users', 'gatepass_gate_incharge_rel', 'gate_id', 'user_id',
        string='Gate Incharge / Staff', tracking=True)
    active = fields.Boolean(string='Active', default=True)

    _sql_constraints = [
        ('gate_number_company_unique', 'unique(gate_number, company_id)',
         'Gate number must be unique per company!'),
    ]

    @api.depends('gate_number', 'name')
    def _compute_display_name(self):
        for gate in self:
            gate.display_name = (
                f"{gate.gate_number} - {gate.name}" if gate.gate_number else (gate.name or '')
            )


class PurposeConfig(models.Model):
    _name = 'gatepass.purpose.config'
    _description = 'Purpose Configuration'
    _order = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Purpose Name', required=True, tracking=True)
    assign_for = fields.Selection([
        ('vehicle', 'Vehicle'),
        ('visitor', 'Visitor'),
    ], string='Type', required=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company,
        help="Leave empty to share this purpose with all companies.")
    active = fields.Boolean(string='Active', default=True)

    _sql_constraints = [
        ('purpose_name_company_unique', 'unique(name, assign_for, company_id)',
         'Purpose name must be unique per type and company!'),
    ]
