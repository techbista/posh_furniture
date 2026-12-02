from odoo import _, fields, models


class GatePassApprovalWizard(models.TransientModel):
    _name = 'gatepass.approval.wizard'
    _description = 'Gate Pass Approval Wizard'

    gatepass_id = fields.Many2one('gatepass.gatepass', string='Gate Pass', required=True)
    approval_notes = fields.Text(string='Notes')

    def action_approve(self):
        self.ensure_one()
        self.gatepass_id.action_approve()
        if self.approval_notes:
            self.gatepass_id.message_post(body=_('Approval Notes: %s', self.approval_notes))
        return {'type': 'ir.actions.act_window_close'}

    def action_reject(self):
        self.ensure_one()
        self.gatepass_id.action_reject()
        if self.approval_notes:
            self.gatepass_id.message_post(body=_('Rejection Notes: %s', self.approval_notes))
        return {'type': 'ir.actions.act_window_close'}
