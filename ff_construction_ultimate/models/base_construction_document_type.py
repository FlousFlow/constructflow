# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ConstructionDocumentType(models.Model):
    _name = 'construction.document.type'
    _description = 'Construction Document Type'
    _order = 'code'

    name = fields.Char(
        string='Name', required=True, translate=True,
    )
    code = fields.Char(
        string='Code', required=True,
    )
    required_for = fields.Selection(
        selection=[
            ('boq', 'BOQ'),
            ('material_request', 'Material Request'),
            ('custody_settlement', 'Custody Settlement'),
            ('subcontractor_certificate', 'Subcontractor Certificate'),
            ('variation', 'Variation Order'),
            ('claim', 'Claim'),
        ],
        string='Required For',
    )
    active = fields.Boolean(
        default=True,
    )

    @api.constrains('code')
    def _check_unique_code(self):
        for rec in self:
            duplicate = self.search([
                ('code', '=', rec.code),
                ('id', '!=', rec.id),
            ], limit=1)
            if duplicate:
                raise ValidationError(_('Document type code must be unique.'))

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'[{rec.code}] {rec.name}'
