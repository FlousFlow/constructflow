from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Reconcile stored project-control figures with the corrected sources."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    subcontract_lines = env['construction.subcontract.line'].search([])
    if subcontract_lines:
        subcontract_lines._compute_certified()
    boq_lines = env['construction.boq.line'].search([])
    if boq_lines:
        boq_lines._compute_actual_costs()
        boq_lines._compute_committed_costs()
        boq_lines._compute_quantity_done()
        boq_lines._compute_progress_percent()
        boq_lines._compute_revenue()
        boq_lines._compute_budget_analysis()
    projects = env['project.project'].search([('is_construction_project', '=', True)])
    if projects:
        projects._compute_boq_totals()
        projects._compute_project_actual_cost()
        projects._compute_boq_contract_variance()
        projects._compute_poc_revenue_totals()
        projects._compute_project_pnl()
        projects._compute_forecast()
