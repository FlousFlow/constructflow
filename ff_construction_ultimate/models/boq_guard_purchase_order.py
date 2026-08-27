# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        domain="[('project_id', '=', project_id)]",
        help='Link this purchase to a BOQ line for budget tracking.',
        ondelete='restrict', index=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='set null', index=True,
    )


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        domain="[('project_id', '=', project_id)]",
        help='Link this purchase line to a BOQ item for budget control.',
        ondelete='restrict', index=True,
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict', index=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
    )
    subcontract_certificate_line_id = fields.Many2one(
        'construction.subcontract.certificate.line',
        string='Subcontract Certificate Line',
        ondelete='restrict', index=True, copy=False,
        help='Certificate line that generated this purchase order line.',
    )

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        if self.boq_line_id:
            if self.boq_line_id.cost_code_id:
                self.cost_code_id = self.boq_line_id.cost_code_id
            if self.boq_line_id.analytic_account_id:
                self.analytic_account_id = self.boq_line_id.analytic_account_id
            if not self.product_id and self.boq_line_id.product_id:
                self.product_id = self.boq_line_id.product_id
