from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Reconcile legacy commitments whose bills lack purchase-line links."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    boq_lines = env['construction.boq.line'].search([])
    if boq_lines:
        boq_lines._compute_committed_costs()
        boq_lines._compute_budget_analysis()
    projects = env['project.project'].search([('is_construction_project', '=', True)])
    if projects:
        projects._compute_boq_totals()
        projects._compute_forecast()
