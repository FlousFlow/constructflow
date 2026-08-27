# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ConstructionEquipment(models.Model):
    _name = 'construction.equipment'
    _description = 'Site Equipment Log'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'date desc, id desc'

    name = fields.Char(string='Equipment Name', required=True, tracking=True, index=True)
    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True, ondelete='restrict', index=True, tracking=True,
    )
    date = fields.Date(
        string='Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    equipment_type = fields.Selection(
        selection=[
            ('owned', 'Owned'),
            ('rented', 'Rented'),
        ],
        string='Type', required=True, default='rented', tracking=True,
    )
    hours_used = fields.Float(string='Hours Used', default=8.0, tracking=True)
    daily_rate = fields.Monetary(
        string='Hourly Cost', currency_field='currency_id', tracking=True,
    )
    total_cost = fields.Monetary(
        string='Total Cost', currency_field='currency_id',
        compute='_compute_total_cost', store=True, tracking=True,
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict', tracking=True,
    )
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        domain="[('project_id', '=', project_id)]",
        ondelete='restrict', tracking=True,
    )
    custody_id = fields.Many2one(
        'construction.site.custody', string='Site Custody',
        domain="[('project_id', '=', project_id), ('state', 'in', ('paid', 'partially_settled'))]",
        ondelete='restrict', tracking=True,
        help='Select site custody to automatically record rented equipment cost as a settlement line.',
    )
    settlement_line_id = fields.Many2one(
        'construction.site.custody.settlement.line', string='Custody Settlement Line',
        readonly=True, copy=False, ondelete='restrict', tracking=True,
    )
    site_id = fields.Many2one(
        'construction.site', string='Site',
        domain="[('project_id', '=', project_id)]", tracking=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='project_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='project_id.company_id', store=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('settlement_submitted', 'Settlement Submitted'),
            ('settled', 'Settled'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )
    notes = fields.Text(string='Notes')

    @api.depends('hours_used', 'daily_rate')
    def _compute_total_cost(self):
        for rec in self:
            rec.total_cost = rec.hours_used * rec.daily_rate if rec.daily_rate else 0.0

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        if self.boq_line_id and self.boq_line_id.cost_code_id:
            self.cost_code_id = self.boq_line_id.cost_code_id

    @api.onchange('project_id')
    def _onchange_project_id(self):
        self.site_id = False
        self.boq_line_id = False
        self.custody_id = False

    # --- Actions ---
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft logs can be submitted.'))
            rec.state = 'submitted'

    def action_approve_and_settle(self):
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted logs can be approved.'))
            
            if rec.custody_id:
                if rec.equipment_type != 'rented':
                    raise UserError(_('Only rented equipment costs can be settled from site custody.'))
                
                # Resolve account from cost code or company settings
                account_id = False
                if rec.cost_code_id and rec.cost_code_id.default_account_id:
                    account_id = rec.cost_code_id.default_account_id.id
                else:
                    account_id = rec.company_id.construction_project_expense_account_id.id
                if not account_id:
                    raise UserError(_(
                        'Configure the cost code account or the Construction '
                        'Project Expense Account before settling equipment.'
                    ))

                # Create settlement line in custody
                settlement_line = self.env['construction.site.custody.settlement.line'].create({
                    'custody_id': rec.custody_id.id,
                    'date': rec.date,
                    'description': _('Equipment Rent: %(name)s (%(hours)s hrs) - Ref: %(ref)s',
                                     name=rec.name, hours=rec.hours_used, ref=rec.name),
                    'boq_line_id': rec.boq_line_id.id if rec.boq_line_id else False,
                    'cost_code_id': rec.cost_code_id.id if rec.cost_code_id else False,
                    'account_id': account_id,
                    'amount': rec.total_cost,
                    'state': 'submitted',
                })
                rec.write({
                    'settlement_line_id': settlement_line.id,
                    'state': 'settlement_submitted',
                })
            else:
                rec.state = 'approved'

    def action_cancel(self):
        for rec in self:
            if rec.state in ('settlement_submitted', 'settled', 'cancelled'):
                raise UserError(_('Cannot cancel settled or already cancelled logs.'))
            rec.state = 'cancelled'

    def action_draft(self):
        for rec in self:
            if rec.state in ('settlement_submitted', 'settled'):
                raise UserError(_('Cannot reset settled logs.'))
            rec.state = 'draft'
