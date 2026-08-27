# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

"""Construction Contract — separate contract entity for better multi-contract
support and cleaner separation of contract terms from project management.
"""

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class ConstructionContract(models.Model):
    _name = 'construction.contract'
    _description = 'Construction Contract'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'date_signing desc, id desc'

    name = fields.Char(
        string='Contract Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='restrict', index=True, tracking=True,
    )

    # --- Contract Type ---
    contract_type = fields.Selection(
        selection=[
            ('client', 'Client Contract'),
            ('subcontract', 'Subcontract'),
            ('supplier', 'Supply Agreement'),
            ('consultant', 'Consultancy Agreement'),
        ],
        string='Contract Type', required=True, default='client', tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner', string='Counterparty', required=True, tracking=True,
    )

    # --- Financial Terms ---
    contract_value = fields.Monetary(
        string='Contract Value', currency_field='currency_id',
        required=True, tracking=True,
    )
    revised_contract_value = fields.Monetary(
        string='Revised Value', currency_field='currency_id',
        compute='_compute_revised_value', store=True,
        help='Contract value after approved variation orders.',
    )
    retention_percent = fields.Float(
        string='Retention %', default=5.0,
        help='Percentage of each certificate held as retention.',
    )
    retention_limit = fields.Monetary(
        string='Retention Cap', currency_field='currency_id',
        help='Maximum total retention. Leave empty for no cap.',
    )
    advance_percent = fields.Float(
        string='Advance Payment %', default=10.0,
    )
    advance_amount = fields.Monetary(
        string='Advance Amount', currency_field='currency_id',
    )

    # --- Dates ---
    date_signing = fields.Date(
        string='Signing Date', tracking=True,
    )
    date_start = fields.Date(string='Start Date', tracking=True)
    date_end = fields.Date(string='End Date', tracking=True)
    warranty_period_months = fields.Integer(
        string='Warranty (Months)', default=12,
    )

    # --- Payment Terms ---
    payment_terms = fields.Text(string='Payment Terms')

    # --- Document ---
    contract_file = fields.Binary(string='Contract File')
    contract_filename = fields.Char(string='File Name')

    # --- Variation Orders ---
    variation_order_ids = fields.One2many(
        'construction.contract.variation.order', 'contract_id',
        string='Variation Orders',
    )
    vo_count = fields.Integer(
        string='VO Count', compute='_compute_vo_count',
    )

    # --- Certificate Tracking ---
    certificate_ids = fields.One2many(
        'construction.certificate', 'contract_id',
        string='Certificates',
    )

    # --- State ---
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('active', 'Active'),
            ('completed', 'Completed'),
            ('terminated', 'Terminated'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )

    # --- Audit ---
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company, required=True,
    )
    notes = fields.Text(string='Notes')

    @api.depends('contract_value', 'variation_order_ids.amount',
                 'variation_order_ids.state')
    def _compute_revised_value(self):
        for contract in self:
            vo_total = sum(
                vo.amount for vo in contract.variation_order_ids
                if vo.state == 'applied' and vo.vo_type == 'addition'
            ) - sum(
                vo.amount for vo in contract.variation_order_ids
                if vo.state == 'applied' and vo.vo_type == 'deduction'
            )
            contract.revised_contract_value = contract.contract_value + vo_total

    @api.depends('variation_order_ids')
    def _compute_vo_count(self):
        for contract in self:
            contract.vo_count = len(contract.variation_order_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.contract'
                ) or _('New')
        return super().create(vals_list)

    # --- Workflow ---
    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft contracts can be confirmed.'))
            if not rec.contract_value or rec.contract_value <= 0:
                raise UserError(_('Please enter a positive contract value.'))
            rec.state = 'confirmed'
        return True

    def action_activate(self):
        for rec in self:
            if rec.state not in ('confirmed',):
                raise UserError(_('Only confirmed contracts can be activated.'))
            rec.state = 'active'
        return True

    def action_complete(self):
        for rec in self:
            if rec.contract_type == 'client':
                outstanding = self.env['construction.advance'].search([
                    ('project_id', '=', rec.project_id.id),
                    ('state', 'in', ('approved', 'received', 'partially_recovered')),
                    ('remaining_amount', '>', 0),
                ])
                if outstanding:
                    raise UserError(_(
                        'Cannot complete the client contract while advance(s) '
                        'are still unrecovered: %(advances)s. Recover the advance '
                        'before completing the contract.',
                        advances=', '.join(outstanding.mapped('name')),
                    ))
            rec.state = 'completed'
        return True

    def action_terminate(self):
        for rec in self:
            rec.state = 'terminated'
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ('completed',):
                raise UserError(_('Cannot cancel a completed contract.'))
            rec.state = 'cancelled'
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ('confirmed', 'active', 'terminated', 'cancelled'):
                raise UserError(_('Only confirmed, active, terminated or cancelled contracts can be reset to draft.'))
            rec.state = 'draft'
        return True
