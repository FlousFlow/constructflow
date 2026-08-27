# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # Inverse One2many fields — required for @api.depends triggers
    material_request_ids = fields.One2many(
        'construction.material.request', 'project_id',
        string='Material Requests',
    )
    custody_ids = fields.One2many(
        'construction.site.custody', 'project_id',
        string='Site Custodies',
    )
    subcontract_ids = fields.One2many(
        'construction.subcontract', 'project_id',
        string='Subcontracts',
    )
    account_move_line_ids = fields.One2many(
        'account.move.line', 'project_id',
        string='Journal Items',
    )

    # --- Report Fields ---
    forecast_final_cost = fields.Monetary(
        string='Forecast Final Cost',
        currency_field='currency_id',
        compute='_compute_forecast', store=True,
    )
    expected_final_margin = fields.Monetary(
        string='Expected Final Margin',
        currency_field='currency_id',
        compute='_compute_forecast', store=True,
    )
    expected_final_margin_percent = fields.Float(
        string='Expected Final Margin %',
        compute='_compute_forecast', store=True,
    )
    total_invoiced_amount = fields.Monetary(
        string='Total Invoiced',
        currency_field='currency_id',
        compute='_compute_cash_position', store=True,
    )
    total_collected_amount = fields.Monetary(
        string='Total Collected',
        currency_field='currency_id',
        compute='_compute_cash_position', store=True,
    )
    open_material_request_count = fields.Integer(
        string='Open Material Requests',
        compute='_compute_open_counts',
    )
    open_custody_count = fields.Integer(
        string='Open Custodies',
        compute='_compute_open_counts',
    )
    active_subcontract_count = fields.Integer(
        string='Active Subcontracts',
        compute='_compute_open_counts',
    )
    overrun_alert = fields.Boolean(
        string='Overrun Alert',
        compute='_compute_overrun_alert', store=True,
    )
    overrun_warning_msg = fields.Text(
        string='Overrun Warning',
        compute='_compute_overrun_warning_msg',
    )

    @api.depends('total_boq_estimated_cost', 'total_project_actual_cost',
                 'total_boq_committed_cost', 'contract_value')
    def _compute_forecast(self):
        for project in self:
            project.forecast_final_cost = max(
                project.total_boq_estimated_cost,
                project.total_project_actual_cost + project.total_boq_committed_cost,
            )
            project.expected_final_margin = project.contract_value - project.forecast_final_cost
            if project.contract_value:
                # Odoo 19 percentage widget expects 0-1 range
                project.expected_final_margin_percent = (
                    project.expected_final_margin / project.contract_value
                )
            else:
                project.expected_final_margin_percent = 0.0

    @api.depends('account_move_line_ids.move_id.state',
                 'account_move_line_ids.move_id.move_type',
                 'account_move_line_ids.move_id.amount_total_signed',
                 'account_move_line_ids.move_id.amount_residual_signed')
    def _compute_cash_position(self):
        for project in self:
            project.total_invoiced_amount = 0.0
            project.total_collected_amount = 0.0

        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return

        moves = self.env['account.move'].search([
            ('state', '=', 'posted'),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('invoice_line_ids.project_id', 'in', real_ids),
        ])
        for project in self:
            project_moves = moves.filtered(
                lambda move: project in move.invoice_line_ids.project_id
            )
            project.total_invoiced_amount = sum(
                move.amount_total_signed for move in project_moves
            )
            project.total_collected_amount = sum(
                move.amount_total_signed - move.amount_residual_signed
                for move in project_moves
            )

    @api.depends(
        'material_request_ids.state',
        'custody_ids.state',
        'subcontract_ids.state',
    )
    def _compute_open_counts(self):
        """Aggregate open counts with read_group for performance (avoids N+1)."""
        for project in self:
            project.open_material_request_count = 0
            project.open_custody_count = 0
            project.active_subcontract_count = 0

        # Skip database queries for virtual/NewId records (e.g. during onchange)
        real_ids = [pid for pid in self.ids if isinstance(pid, int)]
        if not real_ids:
            return

        domain_base = [('project_id', 'in', real_ids)]

        # Flush pending in-memory rows before raw-SQL aggregation
        self.env['construction.material.request'].flush_model(['project_id', 'state'])
        self.env['construction.site.custody'].flush_model(['project_id', 'state'])
        self.env['construction.subcontract'].flush_model(['project_id', 'state'])

        # Use raw SQL for all counts — _read_group is unreliable with related/non-stored fields
        # Material Requests
        self.env.cr.execute("""
            SELECT project_id, COUNT(*) AS cnt
            FROM construction_material_request
            WHERE project_id IN %s
              AND state IN ('draft', 'submitted', 'approved')
            GROUP BY project_id
        """, (tuple(real_ids),))
        mr_map = {row['project_id']: row['cnt'] for row in self.env.cr.dictfetchall()}
        # Custodies
        self.env.cr.execute("""
            SELECT project_id, COUNT(*) AS cnt
            FROM construction_site_custody
            WHERE project_id IN %s
              AND state IN ('draft', 'submitted', 'approved', 'paid', 'partially_settled')
            GROUP BY project_id
        """, (tuple(real_ids),))
        cu_map = {row['project_id']: row['cnt'] for row in self.env.cr.dictfetchall()}
        # Subcontracts
        self.env.cr.execute("""
            SELECT project_id, COUNT(*) AS cnt
            FROM construction_subcontract
            WHERE project_id IN %s
              AND state IN ('active', 'approved')
            GROUP BY project_id
        """, (tuple(real_ids),))
        sc_map = {row['project_id']: row['cnt'] for row in self.env.cr.dictfetchall()}

        for project in self:
            if isinstance(project.id, int):
                project.open_material_request_count = mr_map.get(project.id, 0)
                project.open_custody_count = cu_map.get(project.id, 0)
                project.active_subcontract_count = sc_map.get(project.id, 0)

    @api.depends('total_subcontract_certified', 'total_subcontract_amount',
                 'boq_lines_over_budget_count')
    def _compute_overrun_alert(self):
        for project in self:
            subcontract_overrun = (
                project.total_subcontract_amount > 0
                and project.total_subcontract_certified > project.total_subcontract_amount
            )
            boq_overrun = project.boq_lines_over_budget_count > 0
            project.overrun_alert = subcontract_overrun or boq_overrun

    @api.depends('overrun_alert', 'boq_lines_over_budget_count',
                 'total_subcontract_certified', 'total_subcontract_amount')
    def _compute_overrun_warning_msg(self):
        for project in self:
            parts = []
            # BOQ budget overrun
            if project.boq_lines_over_budget_count > 0:
                parts.append(_(
                    '⚠️ %(count)s item(s) exceeded estimated budget.',
                    count=project.boq_lines_over_budget_count,
                ))
            # Subcontract overrun
            if (project.total_subcontract_amount > 0
                    and project.total_subcontract_certified > project.total_subcontract_amount):
                parts.append(_(
                    '⚠️ Total certified certificates (%(cert)s) exceeded contract value (%(amt)s).',
                    cert=project.total_subcontract_certified,
                    amt=project.total_subcontract_amount,
                ))
            if project.overrun_alert:
                project.overrun_warning_msg = '\n'.join(parts)
            else:
                project.overrun_warning_msg = ''
