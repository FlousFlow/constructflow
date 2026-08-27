from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Reconcile legacy project costs after netting accounting reversals."""
    env = api.Environment(cr, SUPERUSER_ID, {})

    boq_lines = env['construction.boq.line'].search([])
    if boq_lines:
        boq_lines._compute_actual_costs()
        boq_lines._compute_committed_costs()
        boq_lines._compute_budget_analysis()
        boq_lines._compute_poc_revenue()

    projects = env['project.project'].search([
        ('is_construction_project', '=', True),
    ])
    if projects:
        projects._compute_boq_totals()
        projects._compute_boq_contract_variance()
        projects._compute_project_actual_cost()
        projects._compute_completion_percent()
        projects._compute_poc_revenue_totals()
        projects._compute_project_pnl()
        projects._compute_forecast()
