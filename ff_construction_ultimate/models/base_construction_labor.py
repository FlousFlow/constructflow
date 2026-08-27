# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class ConstructionLabor(models.Model):
    _name = 'construction.labor'
    _description = 'Site Labor Daily Log'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True, ondelete='restrict', index=True, tracking=True,
    )
    date = fields.Date(
        string='Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    trade = fields.Selection(
        selection=[
            ('steel_fixer', 'Steel Fixer'),
            ('carpenter', 'Carpenter'),
            ('mason', 'Mason'),
            ('electrician', 'Electrician'),
            ('plumber', 'Plumber'),
            ('painter', 'Painter'),
            ('tiler', 'Tiler'),
            ('laborer', 'General Laborer'),
            ('operator', 'Equipment Operator'),
            ('other', 'Other'),
        ],
        string='Trade', required=True, tracking=True,
    )
    worker_count = fields.Integer(
        string='Workers', required=True, default=1, tracking=True,
    )
    hours = fields.Float(string='Hours', default=8.0, tracking=True)
    rate_per_hour = fields.Monetary(
        string='Rate/Hour', currency_field='currency_id', tracking=True,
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
        help='Select site custody to automatically record labor wages as a settlement line.',
    )
    settlement_line_id = fields.Many2one(
        'construction.site.custody.settlement.line', string='Custody Settlement Line',
        readonly=True, copy=False, ondelete='restrict', tracking=True,
    )
    site_id = fields.Many2one(
        'construction.site', string='Site',
        domain="[('project_id', '=', project_id)]",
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

    @api.depends('worker_count', 'hours', 'rate_per_hour')
    def _compute_total_cost(self):
        for rec in self:
            rec.total_cost = rec.worker_count * rec.hours * rec.rate_per_hour

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        if self.boq_line_id and self.boq_line_id.cost_code_id:
            self.cost_code_id = self.boq_line_id.cost_code_id

    @api.onchange('project_id')
    def _onchange_project_id(self):
        # Auto-fill labor cost code if available in the company
        if self.project_id:
            labor_cc = self.env['construction.cost.code'].search([
                ('company_id', '=', self.project_id.company_id.id),
                ('cost_type', '=', 'labor')
            ], limit=1)
            if labor_cc:
                self.cost_code_id = labor_cc.id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.labor'
                ) or _('New')
        return super().create(vals_list)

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
                # Resolve account from cost code or company settings
                account_id = False
                if rec.cost_code_id and rec.cost_code_id.default_account_id:
                    account_id = rec.cost_code_id.default_account_id.id
                else:
                    account_id = rec.company_id.construction_project_expense_account_id.id
                if not account_id:
                    raise UserError(_(
                        'Configure the cost code account or the Construction '
                        'Project Expense Account before settling labor.'
                    ))

                # Create settlement line in custody
                settlement_line = self.env['construction.site.custody.settlement.line'].create({
                    'custody_id': rec.custody_id.id,
                    'date': rec.date,
                    'description': _('Daily Labor: %(trade)s (%(workers)s workers, %(hours)s hrs) - Ref: %(ref)s',
                                     trade=dict(rec._fields['trade'].selection).get(rec.trade, rec.trade),
                                     workers=rec.worker_count, hours=rec.hours, ref=rec.name),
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
                rec.message_post(body=_('Labor log approved and linked to Site Custody %s.', rec.custody_id.name))
            else:
                rec.state = 'approved'
                rec.message_post(body=_('Labor log approved directly (no custody offset).'))

    def action_cancel(self):
        for rec in self:
            if rec.state in ('settlement_submitted', 'settled'):
                raise UserError(_('Cannot cancel a settled labor log. Please cancel the linked custody settlement line first.'))
            rec.state = 'cancelled'

    def action_draft(self):
        for rec in self:
            if rec.state in ('settlement_submitted', 'settled'):
                raise UserError(_('Cannot reset settled labor logs.'))
            rec.state = 'draft'
