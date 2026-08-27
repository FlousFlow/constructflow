# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionVariationOrder(models.Model):
    _name = 'construction.variation.order'
    _description = 'Variation Order (Change Order)'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'approved': 'ff_construction_ultimate.group_construction_manager',
        'applied': 'ff_construction_ultimate.group_construction_manager',
    }
    _check_company_auto = True
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    subcontract_id = fields.Many2one(
        'construction.subcontract', string='Subcontract',
        required=True, ondelete='restrict',
        domain="[('state', 'in', ['active', 'approved', 'suspended'])]",
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='subcontract_id.project_id', store=True,
    )
    subcontractor_id = fields.Many2one(
        'res.partner', string='Subcontractor',
        related='subcontract_id.subcontractor_id', store=True,
    )
    date = fields.Date(
        string='Date', required=True,
        default=fields.Date.context_today,
    )
    vo_type = fields.Selection(
        selection=[
            ('addition', 'Addition (+)'),
            ('deduction', 'Deduction (-)'),
        ],
        string='Type', required=True, default='addition',
    )
    amount = fields.Monetary(
        string='Amount', required=True,
        currency_field='currency_id',
        tracking=True,
    )
    previous_contract_amount = fields.Monetary(
        string='Previous Contract Amount',
        currency_field='currency_id',
        readonly=True, copy=False,
    )
    new_contract_amount = fields.Monetary(
        string='New Contract Amount',
        currency_field='currency_id',
        compute='_compute_new_amount',
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='subcontract_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='subcontract_id.company_id', store=True,
    )
    reason = fields.Text(
        string='Reason', required=True,
        help='Justification for the variation (e.g., scope change, design revision).',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('applied', 'Applied'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True,
    )
    notes = fields.Text(string='Notes')

    @api.depends('vo_type', 'amount', 'previous_contract_amount')
    def _compute_new_amount(self):
        for vo in self:
            if vo.vo_type == 'addition':
                vo.new_contract_amount = vo.previous_contract_amount + vo.amount
            else:
                vo.new_contract_amount = vo.previous_contract_amount - vo.amount

    @api.constrains('vo_type', 'amount', 'subcontract_id')
    def _check_positive_contract_value(self):
        for vo in self:
            if vo.vo_type == 'deduction' and vo.subcontract_id:
                remaining = vo.previous_contract_amount - vo.amount
                if remaining < 0:
                    raise ValidationError(_(
                        'Deduction amount (%(amount)s) exceeds current contract value (%(contract)s).',
                        amount=vo.amount, contract=vo.previous_contract_amount,
                    ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.variation.order'
                ) or _('New')
        return super().create(vals_list)

    def action_submit(self):
        for vo in self:
            if vo.state != 'draft':
                raise UserError(_('Only draft VOs can be submitted.'))
            vo.write({
                'previous_contract_amount': vo.subcontract_id.contract_amount,
                'state': 'submitted',
            })
        return True

    def action_approve(self):
        if not (
            self.env.user.has_group('ff_construction_ultimate.group_construction_manager')
            or self.env.user.has_group('base.group_system')
        ):
            raise AccessError(_(
                'Only a Construction Manager can approve subcontract variation orders.'
            ))
        for vo in self:
            if vo.state != 'submitted':
                raise UserError(_('Only submitted VOs can be approved.'))
            vo.state = 'approved'
        return True

    def action_apply(self):
        """Apply the variation to the subcontract — updates contract amount."""
        if not (
            self.env.user.has_group('ff_construction_ultimate.group_construction_manager')
            or self.env.user.has_group('base.group_system')
        ):
            raise AccessError(_(
                'Only a Construction Manager can apply subcontract variation orders.'
            ))
        for vo in self:
            if vo.state != 'approved':
                raise UserError(_('Only approved VOs can be applied.'))
            vo.state = 'applied'
            vo.subcontract_id.invalidate_recordset([
                'contract_amount', 'variation_amount',
            ])
            sub = vo.subcontract_id
            sub.message_post(body=_(
                'Variation Order %(vo)s applied: %(type)s %(amount)s. '
                'New contract amount: %(new)s.',
                vo=vo.name, type=vo.vo_type, amount=vo.amount,
                new=sub.contract_amount,
            ))
        return True

    def action_reject(self):
        for vo in self:
            if vo.state not in ('submitted', 'approved'):
                raise UserError(_('Only submitted or approved VOs can be rejected.'))
            vo.state = 'rejected'
        return True

    def action_cancel(self):
        for vo in self:
            if vo.state in ('applied',):
                raise UserError(_('Cannot cancel an applied variation order.'))
            vo.state = 'cancelled'
        return True
