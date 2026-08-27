# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class ProjectProject(models.Model):
    _inherit = 'project.project'

    boq_line_ids = fields.One2many(
        'construction.boq.line', 'project_id',
        string='BOQ Lines',
    )

    # --- Aggregated BOQ Budget ---
    total_boq_contract_amount = fields.Monetary(
        string='Total Contract Amount',
        currency_field='currency_id',
        compute='_compute_boq_totals', store=True,
    )
    total_boq_estimated_cost = fields.Monetary(
        string='Total Estimated Cost',
        currency_field='currency_id',
        compute='_compute_boq_totals', store=True,
    )
    total_boq_actual_cost = fields.Monetary(
        string='Total Actual Cost',
        currency_field='currency_id',
        compute='_compute_boq_totals', store=True,
    )
    total_unallocated_cost = fields.Monetary(
        string='Unallocated Project Cost',
        currency_field='currency_id',
        compute='_compute_project_actual_cost', store=True,
        help='Posted project expense not allocated to a BOQ line. This remains '
             'visible so no project cost is silently omitted.',
    )
    total_project_actual_cost = fields.Monetary(
        string='Total Project Actual Cost',
        currency_field='currency_id',
        compute='_compute_project_actual_cost', store=True,
        help='BOQ actual cost plus unallocated posted project expense.',
    )
    boq_contract_variance = fields.Monetary(
        string='Contract / BOQ Variance',
        currency_field='currency_id',
        compute='_compute_boq_contract_variance', store=True,
        help='Project contract value minus total BOQ sales value.',
    )
    total_boq_committed_cost = fields.Monetary(
        string='Total Committed Cost',
        currency_field='currency_id',
        compute='_compute_boq_totals', store=True,
    )
    total_boq_remaining_budget = fields.Monetary(
        string='Total Remaining Budget',
        currency_field='currency_id',
        compute='_compute_boq_totals', store=True,
    )
    expected_margin_amount = fields.Monetary(
        string='Expected Margin',
        currency_field='currency_id',
        compute='_compute_boq_totals', store=True,
    )
    expected_margin_percent = fields.Float(
        string='Expected Margin %',
        compute='_compute_boq_totals', store=True,
    )
    # --- Completion ---
    completion_percent = fields.Float(
        string='Completion %',
        compute='_compute_completion_percent', store=True,
    )

    # --- POC Revenue Recognition (Egyptian Construction) ---
    total_poc_earned_revenue = fields.Monetary(
        string='POC Earned Revenue',
        currency_field='currency_id',
        compute='_compute_poc_revenue_totals', store=True,
        help='Total earned revenue across all BOQ lines based on POC method.',
    )
    total_over_billed = fields.Monetary(
        string='Over-Billed (Liability)',
        currency_field='currency_id',
        compute='_compute_poc_revenue_totals', store=True,
        help='Total billings in excess of earned revenue — a liability.',
    )
    total_under_billed = fields.Monetary(
        string='Under-Billed (Asset)',
        currency_field='currency_id',
        compute='_compute_poc_revenue_totals', store=True,
        help='Total earned revenue in excess of billings — an asset.',
    )
    billing_variance = fields.Monetary(
        string='Billing Variance',
        currency_field='currency_id',
        compute='_compute_poc_revenue_totals', store=True,
        help='Invoiced minus Earned. Positive = over-billed, Negative = under-billed.',
    )

    # --- Project P&L ---
    actual_profit_loss = fields.Monetary(
        string='Actual Profit / Loss',
        currency_field='currency_id',
        compute='_compute_project_pnl', store=True,
        help='POC Earned Revenue minus Actual Cost. Positive = profit, Negative = loss.',
    )
    actual_margin_percent = fields.Float(
        string='Actual Margin %',
        compute='_compute_project_pnl', store=True,
    )

    # --- Alert ---
    boq_lines_over_budget_count = fields.Integer(
        string='BOQ Lines Over Budget',
        compute='_compute_boq_alerts',
        help='Number of BOQ lines where actual + committed exceeds estimated cost.',
    )
    boq_budget_summary = fields.Text(
        string='Budget Summary',
        compute='_compute_boq_alerts',
    )

    @api.depends('boq_line_ids.total_contract_amount',
                 'boq_line_ids.total_estimated_cost',
                 'boq_line_ids.actual_total_cost',
                 'boq_line_ids.committed_total_cost',
                 'boq_line_ids.remaining_budget')
    def _compute_boq_totals(self):
        """Aggregate all BOQ line totals to project level."""
        for project in self:
            project.total_boq_contract_amount = 0.0
            project.total_boq_estimated_cost = 0.0
            project.total_boq_actual_cost = 0.0
            project.total_boq_committed_cost = 0.0
            project.total_boq_remaining_budget = 0.0
            project.expected_margin_amount = 0.0
            project.expected_margin_percent = 0.0

        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return
        self.env['construction.boq.line'].flush_model([
            'project_id', 'total_contract_amount', 'total_estimated_cost',
            'actual_total_cost', 'committed_total_cost', 'remaining_budget',
        ])
        self.mapped('boq_line_ids').flush_recordset([
            'project_id', 'total_contract_amount', 'total_estimated_cost',
            'actual_total_cost', 'committed_total_cost', 'remaining_budget',
        ])

        self.env.cr.execute("""
            SELECT project_id,
                   COALESCE(SUM(total_contract_amount), 0) AS contract,
                   COALESCE(SUM(total_estimated_cost), 0) AS estimated,
                   COALESCE(SUM(actual_total_cost), 0) AS actual,
                   COALESCE(SUM(committed_total_cost), 0) AS committed,
                   COALESCE(SUM(remaining_budget), 0) AS remaining
            FROM construction_boq_line
            WHERE project_id IN %s
            GROUP BY project_id
        """, (tuple(real_ids),))
        for row in self.env.cr.dictfetchall():
            project = self.browse(row['project_id'])
            project.total_boq_contract_amount = row['contract']
            project.total_boq_estimated_cost = row['estimated']
            project.total_boq_actual_cost = row['actual']
            project.total_boq_committed_cost = row['committed']
            project.total_boq_remaining_budget = row['remaining']
            project.expected_margin_amount = row['contract'] - row['estimated']
            if row['contract']:
                # Odoo 19 percentage widget expects 0-1 range
                project.expected_margin_percent = (
                    (row['contract'] - row['estimated']) / row['contract']
                )

    @api.depends('total_boq_contract_amount', 'contract_value')
    def _compute_boq_contract_variance(self):
        for project in self:
            project.boq_contract_variance = (
                project.contract_value - project.total_boq_contract_amount
            )

    @api.depends(
        'total_boq_actual_cost',
        'account_move_line_ids.debit',
        'account_move_line_ids.credit',
        'account_move_line_ids.boq_line_id',
        'account_move_line_ids.move_id.state',
        'account_move_line_ids.account_id.account_type',
    )
    def _compute_project_actual_cost(self):
        for project in self:
            project.total_unallocated_cost = 0.0
            project.total_project_actual_cost = project.total_boq_actual_cost
        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return
        self.env['account.move.line'].flush_model([
            'project_id', 'boq_line_id', 'debit', 'credit',
            'move_id', 'account_id',
        ])
        self.env['account.move'].flush_model(['state'])
        self.env.cr.execute("""
            SELECT aml.project_id,
                   COALESCE(ABS(SUM(aml.debit - aml.credit)), 0) AS amount
              FROM account_move_line aml
              JOIN account_move am ON am.id = aml.move_id
              JOIN account_account aa ON aa.id = aml.account_id
             WHERE aml.project_id IN %s
               AND aml.boq_line_id IS NULL
               AND am.state = 'posted'
               AND aa.account_type IN
                   ('expense', 'expense_depreciation', 'cost_of_revenue')
          GROUP BY aml.project_id
        """, (tuple(real_ids),))
        unallocated = {
            row['project_id']: row['amount']
            for row in self.env.cr.dictfetchall()
        }
        for project in self:
            project.total_unallocated_cost = unallocated.get(project.id, 0.0)
            project.total_project_actual_cost = (
                project.total_boq_actual_cost + project.total_unallocated_cost
            )

    @api.depends('boq_line_ids.total_estimated_cost',
                 'boq_line_ids.progress_percent')
    def _compute_completion_percent(self):
        """Weighted average of BOQ line progress percentages by estimated cost."""
        for project in self:
            project.completion_percent = 0.0

        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return

        self.env['construction.boq.line'].flush_model([
            'project_id', 'total_estimated_cost', 'progress_percent',
        ])
        self.env.cr.execute("""
            SELECT project_id,
                   CASE WHEN SUM(total_estimated_cost) > 0
                   THEN SUM(progress_percent * total_estimated_cost) / SUM(total_estimated_cost)
                   ELSE 0 END AS completion
            FROM construction_boq_line
            WHERE project_id IN %s
              AND total_estimated_cost > 0
            GROUP BY project_id
        """, (tuple(real_ids),))
        for row in self.env.cr.dictfetchall():
            project = self.browse(row['project_id'])
            project.completion_percent = round(row['completion'] or 0.0, 2)

    @api.depends('boq_line_ids.poc_earned_revenue',
                 'boq_line_ids.invoiced_amount',
                 'boq_line_ids.over_billed_amount',
                 'boq_line_ids.under_billed_amount')
    def _compute_poc_revenue_totals(self):
        """Aggregate POC revenue recognition from BOQ lines to project level."""
        for project in self:
            project.total_poc_earned_revenue = 0.0
            project.total_over_billed = 0.0
            project.total_under_billed = 0.0
            project.billing_variance = 0.0

        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return

        self.env['construction.boq.line'].flush_model([
            'project_id', 'poc_earned_revenue', 'invoiced_amount',
            'over_billed_amount', 'under_billed_amount', 'section',
        ])
        self.env.cr.execute("""
            SELECT project_id,
                   COALESCE(SUM(poc_earned_revenue), 0) AS earned,
                   COALESCE(SUM(invoiced_amount), 0) AS invoiced,
                   COALESCE(SUM(over_billed_amount), 0) AS over_billed,
                   COALESCE(SUM(under_billed_amount), 0) AS under_billed
            FROM construction_boq_line
            WHERE project_id IN %s
              AND section IS NOT TRUE
            GROUP BY project_id
        """, (tuple(real_ids),))
        for row in self.env.cr.dictfetchall():
            project = self.browse(row['project_id'])
            project.total_poc_earned_revenue = row['earned']
            project.total_over_billed = row['over_billed']
            project.total_under_billed = row['under_billed']
            project.billing_variance = row['invoiced'] - row['earned']

    @api.depends('total_poc_earned_revenue', 'total_project_actual_cost')
    def _compute_project_pnl(self):
        """Compute actual profit/loss = earned revenue - actual costs."""
        for project in self:
            revenue = project.total_poc_earned_revenue
            cost = project.total_project_actual_cost
            project.actual_profit_loss = revenue - cost
            if revenue > 0:
                # Odoo 19 percentage widget expects 0-1 range
                project.actual_margin_percent = project.actual_profit_loss / revenue
            else:
                project.actual_margin_percent = 0.0

    @api.depends('boq_line_ids.actual_total_cost',
                 'boq_line_ids.committed_total_cost',
                 'boq_line_ids.total_estimated_cost',
                 'boq_line_ids.remaining_budget')
    def _compute_boq_alerts(self):
        """Aggregate budget alerts from BOQ lines."""
        for project in self:
            project.boq_lines_over_budget_count = 0
            project.boq_budget_summary = ''

        # Skip database queries for virtual/NewId records (e.g. during onchange)
        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return

        # Use raw SQL (consistent with reports_project_project.py)
        self.env['construction.boq.line'].flush_model([
            'project_id', 'actual_total_cost', 'committed_total_cost',
            'total_estimated_cost', 'remaining_budget',
        ])
        self.env.cr.execute("""
            SELECT project_id,
                   COUNT(*) AS line_count,
                   COALESCE(SUM(actual_total_cost + committed_total_cost - total_estimated_cost), 0) AS total_over
            FROM construction_boq_line
            WHERE project_id IN %s
              AND remaining_budget < 0
              AND total_estimated_cost > 0
            GROUP BY project_id
        """, (tuple(real_ids),))
        rows = self.env.cr.dictfetchall()
        over_map = {row['project_id']: row['line_count'] for row in rows}
        detail_map = {row['project_id']: row for row in rows}

        for project in self:
            if not isinstance(project.id, int):
                continue
            count = over_map.get(project.id, 0)
            project.boq_lines_over_budget_count = count
            if count > 0:
                detail = detail_map.get(project.id, {})
                project.boq_budget_summary = _(
                    '⚠️ %(count)s item(s) exceeded estimated budget — '
                    'Total overrun: %(over)s',
                    count=count,
                    over=detail.get('total_over', 0),
                )
            else:
                project.boq_budget_summary = _('✅ All items are within estimated budget.')
