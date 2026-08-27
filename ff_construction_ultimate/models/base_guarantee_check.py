# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionGuaranteeCheck(models.Model):
    _name = 'construction.guarantee.check'
    _description = 'Guarantee Check'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'date_issue desc, id desc'

    name = fields.Char(
        string='Check Number', required=True,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='restrict', required=True, index=True,
        tracking=True,
    )
    bank_name = fields.Char(
        string='Issuing Bank',
        tracking=True,
    )
    amount = fields.Monetary(
        string='Amount', currency_field='currency_id',
        required=True, tracking=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    date_issue = fields.Date(
        string='Issue Date', required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    date_expiry = fields.Date(
        string='Expiry Date', tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('active', 'Active'),
            ('expired', 'Expired'),
            ('returned', 'Returned'),
            ('cashed', 'Cashed'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True,
    )
    notes = fields.Text(
        string='Notes',
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
    )

    # --- Actions ---
    def action_activate(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft guarantee checks can be activated.'))
            rec.state = 'active'
        return True

    def action_expire(self):
        for rec in self:
            if rec.state != 'active':
                raise UserError(_('Only active guarantee checks can expire.'))
            rec.state = 'expired'
            rec.message_post(body=_(
                'Guarantee check %(check)s for project %(project)s has expired.',
                check=rec.name, project=rec.project_id.name,
            ))
        return True

    def action_return(self):
        for rec in self:
            if rec.state not in ('active', 'expired'):
                raise UserError(_('Only active or expired guarantee checks can be returned.'))
            rec.state = 'returned'
            rec.message_post(body=_(
                'Guarantee check %(check)s for project %(project)s has been returned.',
                check=rec.name, project=rec.project_id.name,
            ))
        return True

    def action_cash(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_cfo')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only the Construction CFO can cash guarantee checks.'))
        for rec in self:
            if rec.state not in ('active', 'expired'):
                raise UserError(_('Only active or expired guarantee checks can be cashed.'))
            rec.state = 'cashed'
            rec.message_post(body=_(
                'Guarantee check %(check)s for project %(project)s has been cashed.',
                check=rec.name, project=rec.project_id.name,
            ))
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state not in ('draft', 'active', 'expired'):
                raise UserError(_('Cashed, returned, or already cancelled checks cannot be cancelled.'))
            rec.state = 'cancelled'
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ('cancelled', 'expired'):
                raise UserError(_('Only cancelled or expired checks can be reset to draft.'))
            rec.state = 'draft'
        return True

    @api.constrains('amount', 'date_issue', 'date_expiry')
    def _check_guarantee_values(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Guarantee check amount must be positive.'))
            if rec.date_expiry and rec.date_issue and rec.date_expiry < rec.date_issue:
                raise ValidationError(_('Expiry date cannot be before issue date.'))

    @api.model
    def cron_expire_guarantees(self):
        today = fields.Date.context_today(self)
        checks = self.search([
            ('state', '=', 'active'),
            ('date_expiry', '<', today),
        ])
        checks.action_expire()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.guarantee.check'
                ) or _('New')
        return super().create(vals_list)
