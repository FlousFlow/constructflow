# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionRetention(models.Model):
    _name = 'construction.retention'
    _description = 'Retention Tracking'
    _inherit = ['mail.thread']
    _check_company_auto = True
    _order = 'release_date asc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True, ondelete='restrict', index=True, tracking=True,
        check_company=True,
    )
    certificate_id = fields.Many2one(
        'construction.certificate', string='Certificate',
        ondelete='restrict', check_company=True,
        domain="[('project_id', '=', project_id)]",
    )
    amount = fields.Monetary(
        string='Amount', currency_field='currency_id',
        required=True, tracking=True,
    )
    release_date = fields.Date(
        string='Release Date', tracking=True,
        help='Date when this retention can be released (after warranty).',
    )
    state = fields.Selection(
        selection=[
            ('held', 'Held'),
            ('release_invoiced', 'Release Invoiced'),
            ('released', 'Released'),
        ],
        string='State', default='held', required=True, tracking=True, index=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='project_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='project_id.company_id', store=True,
    )
    notes = fields.Text(string='Notes')
    release_invoice_id = fields.Many2one(
        'account.move', string='Retention Release Invoice',
        readonly=True, copy=False, ondelete='restrict',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.retention'
                ) or _('New')
        return super().create(vals_list)

    def action_release(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can release retention.'))
        for rec in self:
            if rec.state != 'held':
                raise UserError(_('Only held retentions can be released.'))
            today = fields.Date.context_today(rec)
            if not rec.release_date:
                raise UserError(_(
                    'This retention has no release date. Set the release date '
                    '(after the defects liability period) before releasing it.'
                ))
            if rec.release_date > today:
                raise UserError(_(
                    'Retention cannot be released before %(date)s.',
                    date=rec.release_date,
                ))
            account = rec.company_id.construction_client_retention_account_id
            if not account:
                raise UserError(_('Configure the Client Retention Receivable Account before release.'))
            partner = rec.certificate_id.client_id or rec.project_id.client_id
            if not partner:
                raise UserError(_('The project must have a client before releasing retention.'))
            invoice = self.env['account.move'].with_company(rec.company_id).create({
                'move_type': 'out_invoice',
                'partner_id': partner.id,
                'invoice_date': today,
                'ref': rec.name,
                'company_id': rec.company_id.id,
                'project_id': rec.project_id.id,
                'invoice_line_ids': [(0, 0, {
                    'name': _('Retention release — %s', rec.name),
                    'quantity': 1,
                    'price_unit': rec.amount,
                    'account_id': account.id,
                    'tax_ids': False,
                    'project_id': rec.project_id.id,
                })],
            })
            rec.write({
                'release_invoice_id': invoice.id,
                'state': 'release_invoiced',
            })
            rec.message_post(body=_(
                'Retention %(ret)s release invoice %(invoice)s created for project %(project)s.',
                ret=rec.name, invoice=invoice.name, project=rec.project_id.name,
            ))
        return True

    @api.constrains('amount', 'certificate_id', 'project_id')
    def _check_retention_values(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Retention amount must be positive.'))
            if rec.certificate_id and rec.certificate_id.project_id != rec.project_id:
                raise ValidationError(_('Retention certificate must belong to the same project.'))

    @api.model
    def cron_check_release_due(self):
        """Alert when retentions are due for release."""
        today = fields.Date.context_today(self)
        due = self.search([
            ('state', '=', 'held'),
            ('release_date', '<=', today),
        ])
        for ret in due:
            ret.message_post(body=_(
                '🔔 Retention %(ret)s (%(amount)s) is due for release!',
                ret=ret.name, amount=ret.amount,
            ))
