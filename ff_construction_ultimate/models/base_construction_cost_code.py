# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ConstructionCostCode(models.Model):
    _name = 'construction.cost.code'
    _check_company_auto = True
    _description = 'Construction Cost Code'
    _parent_store = True
    _order = 'parent_path, code'

    name = fields.Char(
        string='Name', required=True, translate=True,
    )
    code = fields.Char(
        string='Code', required=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
    )
    parent_id = fields.Many2one(
        'construction.cost.code', string='Parent Cost Code',
        index=True, ondelete='cascade',
    )
    parent_path = fields.Char(
        index=True,
    )
    child_ids = fields.One2many(
        'construction.cost.code', 'parent_id',
        string='Child Cost Codes',
    )
    active = fields.Boolean(
        default=True,
    )
    cost_type = fields.Selection(
        selection=[
            ('material', 'Material'),
            ('labor', 'Labor'),
            ('subcontractor', 'Subcontractor'),
            ('equipment', 'Equipment'),
            ('overhead', 'Overhead'),
            ('site_expense', 'Site Expense'),
            ('other', 'Other'),
        ],
        string='Cost Type', required=True, default='material',
    )
    default_account_id = fields.Many2one(
        'account.account', string='Default Account',
        domain="[('company_ids', 'in', company_id)]",
        help='Default expense account for this cost code.',
    )
    notes = fields.Text(
        string='Notes',
    )

    @api.constrains('code', 'company_id')
    def _check_unique_code_per_company(self):
        for rec in self:
            duplicate = self.search([
                ('code', '=', rec.code),
                ('company_id', '=', rec.company_id.id),
                ('id', '!=', rec.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_('Cost code must be unique per company.'))

    @api.constrains('parent_id')
    def _check_parent_id(self):
        for rec in self:
            if rec.parent_id and rec.parent_id == rec:
                raise ValidationError(_('A cost code cannot be its own parent.'))
            if rec.parent_id and rec.parent_id.company_id != rec.company_id:
                raise ValidationError(
                    _('Parent cost code must belong to the same company.')
                )

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'[{rec.code}] {rec.name}'

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if not args:
            args = []
        if name:
            domain = ['|',
                ('code', operator, name),
                ('name', operator, name),
            ]
            recs = self.search(domain + args, limit=limit)
        else:
            recs = self.search(args, limit=limit)
        return [(rec.id, rec.display_name) for rec in recs]
