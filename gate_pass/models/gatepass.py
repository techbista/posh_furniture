import logging

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

_logger = logging.getLogger(__name__)

GROUP_USER = 'gate_pass.group_gatepass_user'
GROUP_STAFF = 'gate_pass.group_gatepass_gate_staff'
GROUP_APPROVER = 'gate_pass.group_gatepass_approver'
GROUP_MANAGER = 'gate_pass.group_gatepass_manager'


class GatePass(models.Model):
    _name = 'gatepass.gatepass'
    _description = 'Gate Pass Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', required=True, index=True,
        default=lambda self: self.env.company)
    name = fields.Char(
        string='Reference', required=True, copy=False, readonly=True,
        index=True, default=lambda self: _('New'), tracking=True)

    request_type = fields.Selection([
        ('vehicle', 'Vehicle'),
        ('visitor', 'Visitor'),
    ], string='Request Type', required=True, default='vehicle', tracking=True)

    movement_type = fields.Selection([
        ('outgoing', 'Outgoing (Delivery to Customer)'),
        ('incoming', 'Incoming (Receipt from Vendor)'),
        ('other', 'Other'),
    ], string='Movement Type', required=True, default='outgoing', tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('sent', 'Sent for Approval'),
        ('approved', 'Approved'),
        ('in', 'In'),
        ('out', 'Out'),
        ('completed', 'Completed'),
    ], string='Status', default='draft', copy=False, tracking=True, index=True)

    gate_id = fields.Many2one(
        'gatepass.gate.config', string='Gate', required=True, tracking=True,
        check_company=True,
        domain="[('active', '=', True), '|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    purpose_id = fields.Many2one(
        'gatepass.purpose.config', string='Purpose', required=True, tracking=True,
        check_company=True,
        domain="[('active', '=', True), ('assign_for', '=', request_type), "
               "'|', ('company_id', '=', False), ('company_id', '=', company_id)]")

    people_count = fields.Integer(string='People Count', default=1, tracking=True)
    people_ids = fields.One2many('gatepass.people', 'gatepass_id', string='People Details')
    main_person_name = fields.Char(
        string='People Names', compute='_compute_main_person_name', store=True)

    notes = fields.Html(string='Notes', sanitize=True, sanitize_tags=False)
    detail_purpose = fields.Html(
        string='Detail Purpose', sanitize=True, sanitize_tags=False,
        help='Detailed purpose of the visit')
    visitor_audio = fields.Binary('Purpose Audio')
    audio_filename = fields.Char('Audio Filename')

    entry_time = fields.Datetime(string='Entry Time', copy=False)
    exit_time = fields.Datetime(string='Exit Time', copy=False)
    approval_date = fields.Datetime(string='Approval Date', copy=False)

    vehicle_number = fields.Char(string='Vehicle Number', tracking=True)
    vehicle_type = fields.Selection([
        ('truck', 'Truck'),
        ('pickup', 'Pickup'),
        ('car', 'Car'),
        ('motorcycle', 'Motorcycle'),
        ('other', 'Other'),
    ], string='Vehicle Type', tracking=True)

    partner_id = fields.Many2one(
        'res.partner', string='Customer / Vendor', check_company=True, tracking=True)
    order_reference = fields.Char(
        string='Order / Document Reference',
        help='Sales order, purchase order, challan or any reference number.')

    # attachment=True stores the image as ir.attachment, not in the DB column
    entry_photo = fields.Binary(string='Entry Photo', attachment=True, copy=False)
    exit_photo = fields.Binary(string='Exit Photo', attachment=True, copy=False)
    entry_photo_filename = fields.Char(string='Entry Photo Filename', copy=False)
    exit_photo_filename = fields.Char(string='Exit Photo Filename', copy=False)

    requested_by = fields.Many2one(
        'res.users', string='Requested By', default=lambda self: self.env.user,
        index=True, copy=False)
    approved_by = fields.Many2one('res.users', string='Approved By', copy=False)

    # -----------------------------------------------------------------------
    # Compute / onchange
    # -----------------------------------------------------------------------

    @api.depends('people_ids.name')
    def _compute_main_person_name(self):
        for rec in self:
            names = [p.name for p in rec.people_ids if p.name]
            rec.main_person_name = ', '.join(names) if names else _('No Person')

    @api.onchange('people_count')
    def _onchange_people_count(self):
        current = len(self.people_ids)
        if self.people_count < current:
            self.people_ids = [Command.delete(p.id) for p in self.people_ids[max(self.people_count, 0):]]
        elif self.people_count > current:
            self.people_ids = [
                Command.create({'name': f'Person {i + 1}'})
                for i in range(current, self.people_count)
            ]

    @api.onchange('company_id')
    def _onchange_company_id(self):
        if self.gate_id.company_id and self.gate_id.company_id != self.company_id:
            self.gate_id = False
        if self.purpose_id.company_id and self.purpose_id.company_id != self.company_id:
            self.purpose_id = False

    @api.onchange('request_type')
    def _onchange_request_type(self):
        if self.purpose_id and self.purpose_id.assign_for != self.request_type:
            self.purpose_id = False

    # -----------------------------------------------------------------------
    # Validation
    #
    # Kept out of @api.constrains on purpose: constraints fire on every write
    # (including photo-only auto-saves from the mobile form) and raised errors
    # crash the Odoo mobile save handler. Validation runs only from the
    # "Send for Approval" action.
    # -----------------------------------------------------------------------

    def _validate_before_send(self):
        for record in self:
            if not record.people_ids:
                raise ValidationError(_('Please add at least one person before proceeding.'))
            missing = record.people_ids.filtered(lambda p: not p.mobile)
            if missing:
                names = ', '.join(p.name or _('Unnamed') for p in missing)
                raise ValidationError(
                    _('All people must have a Mobile Number. Missing for: %s', names))
            if record.request_type == 'vehicle':
                if not record.vehicle_number:
                    raise ValidationError(_('Please fill in the Vehicle Number before proceeding.'))
                if record.movement_type in ('outgoing', 'incoming') and not record.partner_id:
                    raise ValidationError(
                        _('Please select the Customer / Vendor before proceeding.'))

    # -----------------------------------------------------------------------
    # Access helpers
    # -----------------------------------------------------------------------

    def _check_group(self, xmlid, message):
        user = self.env.user
        if not (user.has_group(xmlid) or user.has_group(GROUP_MANAGER)):
            raise AccessError(message)

    def _check_state(self, allowed):
        for rec in self:
            if rec.state not in allowed:
                raise UserError(
                    _('Gate pass %(name)s is in state "%(state)s" and cannot perform this action.',
                      name=rec.name, state=dict(self._fields['state'].selection).get(rec.state)))

    # -----------------------------------------------------------------------
    # ORM overrides
    # -----------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('gatepass.gatepass') or _('New')
        return super().create(vals_list)

    def unlink(self):
        if not self.env.user.has_group(GROUP_MANAGER):
            if any(rec.state != 'draft' for rec in self):
                raise UserError(_('Only draft gate passes can be deleted.'))
        return super().unlink()

    # -----------------------------------------------------------------------
    # Workflow actions
    # -----------------------------------------------------------------------

    def action_send_for_approval(self):
        self._check_group(GROUP_USER, _("You don't have Gate Pass access rights."))
        self._check_state(['draft'])
        self._validate_before_send()
        self.write({'state': 'sent'})
        for rec in self:
            rec._send_approval_notification()
            rec.message_post(
                body=_('Gate pass sent for approval.'),
                message_type='comment', subtype_xmlid='mail.mt_comment')
        return True

    def _get_approver_users(self):
        self.ensure_one()
        group_sudo = self.env.ref(GROUP_APPROVER).sudo()
        manager_sudo = self.env.ref(GROUP_MANAGER).sudo()
        users = (group_sudo.users | manager_sudo.users).filtered(
            lambda u: u.active and self.company_id in u.company_ids)
        return users

    def _send_approval_notification(self):
        self.ensure_one()
        try:
            for user in self._get_approver_users():
                self.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=_('Gate Pass Approval Required'),
                    note=_('Gate Pass %s requires your approval.', self.name),
                    user_id=user.id)
        except Exception as e:  # never block the workflow on notifications
            _logger.warning('Failed to schedule approval activities for %s: %s', self.name, e)

    def _close_approval_activities(self):
        try:
            self.activity_feedback(['mail.mail_activity_data_todo'])
        except Exception as e:
            _logger.warning('Failed to close approval activities: %s', e)

    def action_approve(self):
        self._check_group(GROUP_APPROVER, _("You don't have Approver access rights."))
        self._check_state(['sent'])
        self.write({
            'state': 'approved',
            'approval_date': fields.Datetime.now(),
            'approved_by': self.env.user.id,
        })
        self._close_approval_activities()
        for rec in self:
            rec.message_post(
                body=_('Gate pass approved by %s', self.env.user.name),
                message_type='comment', subtype_xmlid='mail.mt_comment')
        return True

    def action_reject(self):
        self._check_group(GROUP_APPROVER, _("You don't have Approver access rights."))
        self._check_state(['sent'])
        self.write({'state': 'draft'})
        self._close_approval_activities()
        for rec in self:
            rec.message_post(
                body=_('Gate pass rejected by %s', self.env.user.name),
                message_type='comment', subtype_xmlid='mail.mt_comment')
        return True

    def action_mark_in(self):
        """'Mark Entry' button is invisible until entry_photo is saved (view-enforced)."""
        self._check_group(GROUP_STAFF, _("You don't have Gate Staff access rights."))
        self._check_state(['approved'])
        now = fields.Datetime.now()
        self.write({'state': 'in', 'entry_time': now})
        for rec in self:
            rec.message_post(
                body=_('Vehicle/Visitor entered at %s', fields.Datetime.to_string(now)),
                message_type='comment', subtype_xmlid='mail.mt_comment')
        return True

    def action_mark_out(self):
        """'Mark Exit' button is invisible until exit_photo is saved (view-enforced)."""
        self._check_group(GROUP_STAFF, _("You don't have Gate Staff access rights."))
        self._check_state(['in'])
        now = fields.Datetime.now()
        self.write({'state': 'out', 'exit_time': now})
        for rec in self:
            rec.message_post(
                body=_('Vehicle/Visitor exited at %s', fields.Datetime.to_string(now)),
                message_type='comment', subtype_xmlid='mail.mt_comment')
        return True

    def action_complete(self):
        self._check_group(GROUP_STAFF, _("You don't have Gate Staff access rights."))
        self._check_state(['out'])
        self.write({'state': 'completed'})
        for rec in self:
            rec.message_post(
                body=_('Gate pass completed'),
                message_type='comment', subtype_xmlid='mail.mt_comment')
        return True
