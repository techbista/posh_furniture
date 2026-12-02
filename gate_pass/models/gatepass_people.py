from odoo import fields, models


class GatePassPeople(models.Model):
    _name = 'gatepass.people'
    _description = 'People details for gate pass'

    gatepass_id = fields.Many2one(
        'gatepass.gatepass', string='Gate Pass', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(
        related='gatepass_id.company_id', store=True, index=True, readonly=True)
    name = fields.Char(string='Name', required=True)
    id_type = fields.Selection([
        ('nid', 'National ID'),
        ('passport', 'Passport'),
        ('driving_license', 'Driving License'),
        ('company_id', 'Company ID'),
    ], string='ID Type')
    id_number = fields.Char(string='ID Number')
    mobile = fields.Char(string='Mobile Number')
    request_type = fields.Selection(related='gatepass_id.request_type', string='Request Type')
