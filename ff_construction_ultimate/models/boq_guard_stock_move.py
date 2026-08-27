# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        help='Link stock move to a BOQ line for material cost tracking.',
        ondelete='set null', index=True,
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict', index=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        ondelete='set null', index=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        help='Project analytic account for cost accounting.',
        ondelete='set null', index=True,
    )

    def _get_analytic_distribution(self):
        """Override to inject project analytic account into stock accounting entries.

        When a stock move is linked to a construction project, the project's
        analytic account receives 100% of the cost distribution.

        This feeds into _prepare_analytic_lines() → account.analytic.line
        → account.move.line.analytic_distribution.

        Priority:
          1. Explicit analytic_account_id on the stock move
          2. Project's analytic_account_id (from project_id)
          3. Parent's default (empty dict)
        """
        if self.analytic_account_id:
            return {str(self.analytic_account_id.id): 100}
        if self.project_id and self.project_id.analytic_account_id:
            return {str(self.project_id.analytic_account_id.id): 100}
        return super()._get_analytic_distribution()


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='set null',
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        ondelete='set null',
    )
