# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ConstructionSite(models.Model):
    _name = 'construction.site'
    _check_company_auto = True
    _description = 'Construction Site'
    _order = 'project_id, name'

    name = fields.Char(
        string='Name', required=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True, index=True,
        domain="[('is_construction_project', '=', True)]",
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
    )
    location_id = fields.Many2one(
        'stock.location', string='Stock Location',
        domain="[('company_id', '=', company_id), ('usage', 'in', ['internal', 'transit'])]",
        help='Stock location used for this site (e.g., site warehouse).',
    )
    responsible_user_id = fields.Many2one(
        'res.users', string='Site Responsible',
        domain="[('company_id', '=', company_id)]",
    )
    address = fields.Char(
        string='Address',
    )
    active = fields.Boolean(
        default=True,
    )
    notes = fields.Text(
        string='Notes',
    )

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.project_id:
            self.company_id = self.project_id.company_id
            self.location_id = self.project_id.stock_location_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('project_id'):
                project = self.env['project.project'].browse(vals['project_id'])
                vals.setdefault('company_id', project.company_id.id)
                vals.setdefault('location_id', project.stock_location_id.id)
        return super().create(vals_list)

    @api.constrains('name', 'project_id')
    def _check_unique_site_per_project(self):
        for rec in self:
            duplicate = self.search([
                ('name', '=', rec.name),
                ('project_id', '=', rec.project_id.id),
                ('id', '!=', rec.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_('Site name must be unique per project.'))

    @api.constrains('project_id', 'company_id')
    def _check_company(self):
        for rec in self:
            if rec.project_id.company_id and rec.company_id and rec.project_id.company_id != rec.company_id:
                raise ValidationError(
                    _('Site company must match project company.')
                )

    @api.depends('name', 'project_id.name')
    def _compute_display_name(self):
        for rec in self:
            name = rec.name
            if rec.project_id:
                name = f'{rec.project_id.name} / {rec.name}'
            rec.display_name = name
