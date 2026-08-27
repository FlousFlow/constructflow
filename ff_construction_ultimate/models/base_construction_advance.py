# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionAdvance(models.Model):
    _name = 'construction.advance'
    _description = 'Client Advance Payment'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'approved': 'ff_construction_ultimate.group_construction_project_manager',
        'received': 'ff_construction_ultimate.group_construction_accountant',
    }
    _check_company_auto = True
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        required=True, ondelete='restrict', index=True, tracking=True,
    )
    client_id = fields.Many2one(
        'res.partner', string='Client',
        related='project_id.client_id', store=True,
    )
    amount = fields.Monetary(
        string='Amount', currency_field='currency_id',
        required=True, tracking=True,
    )
    recovered_amount = fields.Monetary(
        string='Recovered', currency_field='currency_id',
        compute='_compute_recovered', store=True,
    )
    remaining_amount = fields.Monetary(
        string='Remaining', currency_field='currency_id',
        compute='_compute_recovered', store=True,
    )
    recovery_percent = fields.Float(
        string='Recovery % from Each Certificate',
        default=10.0,
        help='Percentage of each certificate amount to deduct towards advance recovery.',
    )
    date = fields.Date(
        string='Payment Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='project_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        compute='_compute_company_id', store=True, readonly=False,
        default=lambda self: self.env.company,
    )

    @api.depends('project_id')
    def _compute_company_id(self):
        for rec in self:
            rec.company_id = rec.project_id.company_id or self.env.company or self.env.ref('base.main_company')
    journal_id = fields.Many2one(
        'account.journal', string='Payment Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        tracking=True,
    )
    payment_id = fields.Many2one(
        'account.payment', string='Payment', readonly=True,
        help='Client payment registered for this advance.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('approved', 'Approved'),
            ('received', 'Received'),
            ('partially_recovered', 'Partially Recovered'),
            ('fully_recovered', 'Fully Recovered'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )
    notes = fields.Text(string='Notes')

    certificate_ids = fields.One2many(
        'construction.certificate', 'advance_id',
        string='Recovery Certificates', readonly=True,
    )

    @api.depends(
        'amount', 'certificate_ids.state', 'certificate_ids.advance_recovery',
    )
    def _compute_recovered(self):
        for rec in self:
            if rec.state == 'draft':
                rec.recovered_amount = 0.0
                rec.remaining_amount = rec.amount
                continue
            certificates = rec.certificate_ids.filtered(
                lambda cert: cert.state in ('approved', 'invoiced', 'paid')
            )
            rec.recovered_amount = sum(certificates.mapped('advance_recovery'))
            rec.remaining_amount = rec.amount - rec.recovered_amount
            # NOTE: state transitions are NOT performed here. A computed field
            # must not mutate workflow state; state is advanced explicitly by
            # the certificate approval flow (see action_approve on
            # construction.certificate).

    def _sync_recovery_state(self):
        """Advance workflow state from recovery status (called on approval)."""
        for rec in self:
            if rec.state == 'received' and rec.recovered_amount > 0:
                rec.state = 'partially_recovered'
            if rec.state == 'partially_recovered' and rec.remaining_amount <= 0:
                rec.state = 'fully_recovered'

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.project_id:
            if self.project_id.contract_value and self.project_id.advance_payment_rate:
                self.amount = self.project_id.contract_value * (self.project_id.advance_payment_rate / 100.0)
            else:
                self.amount = 0.0
            if self.project_id.advance_payment_rate:
                self.recovery_percent = self.project_id.advance_payment_rate

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.advance'
                ) or _('New')
        return super().create(vals_list)

    def action_approve(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_project_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Project Manager can approve client advances.'))
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft advances can be approved.'))
            if rec.amount <= 0:
                raise UserError(_('Advance amount must be positive.'))
            if not rec.client_id:
                raise UserError(_('Please specify a Client on the Project first.'))
            rec.state = 'approved'
        return True

    def action_receive(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can receive client advances.'))
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Only approved advances can be received.'))
            if rec.payment_id:
                raise UserError(_('A payment is already linked to this advance.'))
            if not rec.journal_id:
                raise UserError(_('Please select a Payment Journal first.'))
            advance_account = rec.company_id.construction_client_advance_account_id
            if not advance_account:
                raise UserError(_('Configure the Client Advance Liability Account before receiving advances.'))
            
            # Create the account.payment
            payment = self.env['account.payment'].create({
                'payment_type': 'inbound',
                'partner_type': 'customer',
                'partner_id': rec.client_id.id,
                'amount': rec.amount,
                'date': rec.date,
                'journal_id': rec.journal_id.id,
                'destination_account_id': advance_account.id,
                'memo': _('Advance Payment from %(client)s for Project %(project)s - %(ref)s',
                         client=rec.client_id.name, project=rec.project_id.name, ref=rec.name),
            })
            payment.action_post()
            rec.write({
                'payment_id': payment.id,
                'state': 'received',
            })
        return True

    def action_cancel(self):
        for rec in self:
            required_group = (
                'ff_construction_ultimate.group_construction_accountant'
                if rec.payment_id
                else 'ff_construction_ultimate.group_construction_project_manager'
            )
            if not (
                self.env.is_superuser()
                or self.env.user.has_group('base.group_system')
                or self.env.user.has_group(required_group)
            ):
                raise AccessError(_('You are not allowed to cancel this client advance.'))
            if rec.state in ('fully_recovered',):
                raise UserError(_('Cannot cancel a fully recovered advance.'))
            if rec.recovered_amount:
                raise UserError(_('Cannot cancel an advance that has already been recovered.'))
            if rec.payment_id:
                try:
                    rec.payment_id.action_draft()
                    rec.payment_id.action_cancel()
                except Exception as e:
                    raise UserError(_('Could not cancel linked payment: %s') % str(e))
            rec.state = 'cancelled'
        return True

    @api.model
    def cron_check_advance_recovery(self):
        """Alert on advances not fully recovered when project is near completion."""
        advances = self.search([
            ('state', 'in', ['approved', 'received', 'partially_recovered']),
            ('remaining_amount', '>', 0),
        ])
        for adv in advances:
            if adv.project_id.completion_percent > 80:
                adv.message_post(body=_(
                    '⚠️ Project %(project)s is %(pct)s%% complete but advance '
                    '%(adv)s still has %(rem)s remaining to recover.',
                    project=adv.project_id.name,
                    pct=adv.project_id.completion_percent,
                    adv=adv.name, rem=adv.remaining_amount,
                ))
                # Create activity for project manager
                if adv.project_id.project_manager_id:
                    adv.project_id.activity_schedule(
                        'mail.mail_activity_data_todo',
                        note=_('Check advance recovery for %(adv)s — %(rem)s remaining.',
                               adv=adv.name, rem=adv.remaining_amount),
                        user_id=adv.project_id.project_manager_id.id,
                    )

    @api.constrains('amount', 'project_id')
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Advance amount must be positive.'))
            if rec.project_id.contract_value and rec.amount > rec.project_id.contract_value:
                raise ValidationError(_(
                    'Advance (%(adv)s) cannot exceed contract value (%(contract)s).',
                    adv=rec.amount, contract=rec.project_id.contract_value,
                ))
