# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

"""Client-side Variation Order (change order / أمر تغييري للعميل).

Separate from subcontractor VOs (in the subcontractor module).
This model handles change orders on the main client contract.
"""

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionContractVariationOrder(models.Model):
    _name = 'construction.contract.variation.order'
    _description = 'Contract Variation Order (Client)'
    _inherit = ['mail.thread']
    _check_company_auto = True
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    contract_id = fields.Many2one(
        'construction.contract', string='Contract',
        required=True, ondelete='restrict', index=True, tracking=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='contract_id.project_id', store=True,
    )
    partner_id = fields.Many2one(
        'res.partner', string='Client',
        related='contract_id.partner_id', store=True,
    )

    # --- VO Details ---
    date = fields.Date(
        string='Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    vo_type = fields.Selection(
        selection=[
            ('addition', 'Addition (+)'),
            ('deduction', 'Deduction (-)'),
        ],
        string='Type', required=True, default='addition', tracking=True,
    )
    amount = fields.Monetary(
        string='Amount', currency_field='currency_id',
        required=True, tracking=True,
        help='Amount of change. Positive for additions, the sign is handled by VO type.',
    )
    previous_contract_value = fields.Monetary(
        string='Previous Contract Value', currency_field='currency_id',
        readonly=True, copy=False,
    )
    new_contract_value = fields.Monetary(
        string='New Contract Value', currency_field='currency_id',
        compute='_compute_new_value', store=True,
    )

    # --- Reason & Approval ---
    reason = fields.Text(string='Reason for Change', required=True)
    approved_by = fields.Many2one(
        'res.users', string='Approved By', tracking=True,
    )
    approved_date = fields.Datetime(string='Approved Date', tracking=True)

    # --- State ---
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('applied', 'Applied'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )

    # --- Audit ---
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='contract_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='contract_id.company_id', store=True,
    )
    notes = fields.Text(string='Notes')

    @api.depends('previous_contract_value', 'vo_type', 'amount')
    def _compute_new_value(self):
        for vo in self:
            if vo.vo_type == 'addition':
                vo.new_contract_value = vo.previous_contract_value + vo.amount
            else:
                vo.new_contract_value = vo.previous_contract_value - vo.amount

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.contract.variation.order'
                ) or _('New')
            if vals.get('contract_id') and 'previous_contract_value' not in vals:
                contract = self.env['construction.contract'].browse(vals['contract_id'])
                vals['previous_contract_value'] = contract.revised_contract_value
        return super().create(vals_list)

    @api.constrains('amount', 'vo_type', 'previous_contract_value')
    def _check_amount(self):
        for vo in self:
            if vo.amount <= 0:
                raise ValidationError(_('Variation amount must be positive.'))
            if vo.vo_type == 'deduction' and vo.amount > vo.previous_contract_value:
                raise ValidationError(_(
                    'Deduction (%(ded)s) cannot exceed current contract value (%(val)s).',
                    ded=vo.amount, val=vo.previous_contract_value,
                ))

    # --- Workflow ---
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft VOs can be submitted.'))
            if not rec.reason:
                raise UserError(_('Please provide a reason for the change.'))
            rec.write({
                'previous_contract_value': rec.contract_id.revised_contract_value,
                'state': 'submitted',
            })
        return True

    def action_approve(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Manager can approve client variation orders.'))
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted VOs can be approved.'))
            rec.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_date': fields.Datetime.now(),
            })
        return True

    def action_apply(self):
        """Apply the VO — updates contract revised value."""
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Manager can apply client variation orders.'))
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Only approved VOs can be applied.'))
            rec.state = 'applied'
            rec.message_post(body=_(
                'Variation Order %(vo)s applied — Contract %(contract)s '
                'updated from %(prev)s to %(new)s.',
                vo=rec.name, contract=rec.contract_id.name,
                prev=rec.previous_contract_value, new=rec.new_contract_value,
            ))
        return True

    def action_reject(self):
        for rec in self:
            if rec.state not in ('submitted',):
                raise UserError(_('Only submitted VOs can be rejected.'))
            rec.state = 'rejected'
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ('applied',):
                raise UserError(_('Cannot cancel an applied VO.'))
            rec.state = 'cancelled'
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state in ('rejected',):
                rec.state = 'draft'
        return True
