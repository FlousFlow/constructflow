# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    subcontract_ids = fields.One2many(
        'construction.subcontract', 'project_id',
        string='Subcontracts',
    )
    subcontract_count = fields.Integer(
        string='Subcontract Count',
        compute='_compute_subcontract_kpis',
    )
    total_subcontract_amount = fields.Monetary(
        string='Total Subcontract Value',
        currency_field='currency_id',
        compute='_compute_subcontract_kpis',
    )
    total_subcontract_certified = fields.Monetary(
        string='Total Subcontract Certified',
        currency_field='currency_id',
        compute='_compute_subcontract_kpis',
    )
    total_subcontract_billed = fields.Monetary(
        string='Total Subcontract Billed',
        currency_field='currency_id',
        compute='_compute_subcontract_kpis',
    )
    total_subcontract_paid = fields.Monetary(
        string='Total Subcontract Paid',
        currency_field='currency_id',
        compute='_compute_subcontract_kpis',
    )
    total_subcontract_remaining = fields.Monetary(
        string='Remaining Subcontract',
        currency_field='currency_id',
        compute='_compute_subcontract_kpis',
    )

    @api.depends('subcontract_ids.contract_amount',
                 'subcontract_ids.certified_amount',
                 'subcontract_ids.billed_amount',
                 'subcontract_ids.paid_amount',
                 'subcontract_ids.remaining_contract_amount')
    def _compute_subcontract_kpis(self):
        for project in self:
            subs = project.subcontract_ids
            project.subcontract_count = len(subs)
            project.total_subcontract_amount = sum(subs.mapped('contract_amount'))
            project.total_subcontract_certified = sum(subs.mapped('certified_amount'))
            project.total_subcontract_billed = sum(subs.mapped('billed_amount'))
            project.total_subcontract_paid = sum(subs.mapped('paid_amount'))
            project.total_subcontract_remaining = sum(subs.mapped('remaining_contract_amount'))
