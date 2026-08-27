# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, _
from odoo.exceptions import UserError


class ConstructionRequiredDocumentRule(models.Model):
    _name = 'construction.required.document.rule'
    _check_company_auto = True
    _description = 'Required Document Rule'
    _order = 'model_name, document_type_id'

    name = fields.Char(
        string='Name', required=True,
    )
    model_name = fields.Char(
        string='Model', required=True,
        help='Technical model name (e.g., construction.material.request).',
    )
    document_type_id = fields.Many2one(
        'construction.document.type', string='Document Type',
        required=True, ondelete='cascade',
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        help='Leave empty to apply to all projects.',
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        help='Leave empty to apply to all cost codes.',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company,
    )
    amount_threshold = fields.Monetary(
        string='Amount Threshold',
        currency_field='currency_id',
        help='Rule applies only if amount exceeds this threshold.',
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    required = fields.Boolean(
        string='Required', default=True,
        help='If checked, document is mandatory before approval.',
    )
    active = fields.Boolean(
        default=True,
    )

    def check_required_documents(self, record, attachments=None, amount=0.0):
        """Enforce configured document types before workflow approval."""
        record.ensure_one()
        project = getattr(record, 'project_id', False)
        company = getattr(record, 'company_id', False) or self.env.company
        rules = self.search([
            ('active', '=', True),
            ('required', '=', True),
            ('model_name', '=', record._name),
            ('company_id', 'in', (False, company.id)),
            '|', ('project_id', '=', False), ('project_id', '=', project.id if project else False),
        ])
        applicable = rules.filtered(
            lambda rule: not rule.amount_threshold or amount >= rule.amount_threshold
        )
        attachments = attachments or self.env['ir.attachment']
        present_types = attachments.mapped('construction_document_type_id')
        missing_rules = applicable.filtered(
            lambda rule: rule.document_type_id not in present_types
        )
        if missing_rules:
            missing = missing_rules.mapped('document_type_id.name')
            raise UserError(_(
                'Missing required supporting documents: %s',
                ', '.join(missing),
            ))
        return True


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    construction_document_type_id = fields.Many2one(
        'construction.document.type', string='Construction Document Type',
        ondelete='restrict', index=True,
    )
