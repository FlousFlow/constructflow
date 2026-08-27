# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import date


class ConstructionFlowAuditor(models.Model):
    _name = 'construction.flow.auditor'
    _description = 'Project Flow Auditor'
    _inherit = ['mail.thread']
    _check_company_auto = True
    _order = 'overall_risk_score desc, id desc'

    name = fields.Char(
        string='Audit Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True, ondelete='restrict', index=True, tracking=True,
    )
    date = fields.Date(
        string='Audit Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    auditor_id = fields.Many2one(
        'res.users', string='Auditor',
        default=lambda self: self.env.user,
    )

    # ==============================
    # 7 HEALTH CHECKS
    # ==============================

    # 1. Budget Health
    budget_health = fields.Selection(
        selection=[
            ('green', 'Green — Within Budget'),
            ('yellow', 'Yellow — Budget Warning'),
            ('red', 'Red — Over Budget'),
        ],
        string='1. Budget Health', compute='_compute_health_checks', store=True,
    )
    budget_overrun_percent = fields.Float(
        string='Budget Overrun %',
        compute='_compute_health_checks', store=True,
    )

    # 2. Schedule Health
    schedule_health = fields.Selection(
        selection=[
            ('green', 'Green — On Schedule'),
            ('yellow', 'Yellow — Slight Delay'),
            ('red', 'Red — Significant Delay'),
        ],
        string='2. Schedule Health', compute='_compute_health_checks', store=True,
    )
    schedule_days_behind = fields.Integer(
        string='Days Behind Schedule',
        compute='_compute_health_checks', store=True,
    )

    # 3. Billing Health (Over/Under Billing)
    billing_health = fields.Selection(
        selection=[
            ('green', 'Green — Billing Matches Progress'),
            ('yellow', 'Yellow — Slight Under-Billing'),
            ('red', 'Red — Significant Under/Over Billing'),
        ],
        string='3. Billing Health', compute='_compute_health_checks', store=True,
    )
    billing_gap_percent = fields.Float(
        string='Billing Gap %',
        compute='_compute_health_checks', store=True,
    )

    # 4. Collection Health
    collection_health = fields.Selection(
        selection=[
            ('green', 'Green — Collections on Track'),
            ('yellow', 'Yellow — Some Overdue'),
            ('red', 'Red — Significant Overdue'),
        ],
        string='4. Collection Health', compute='_compute_health_checks', store=True,
    )
    collection_gap = fields.Monetary(
        string='Uncollected Amount', currency_field='currency_id',
        compute='_compute_health_checks', store=True,
    )

    # 5. Subcontractor Risk
    subcontractor_health = fields.Selection(
        selection=[
            ('green', 'Green — Subcontractors Under Control'),
            ('yellow', 'Yellow — Some Risk'),
            ('red', 'Red — High Risk'),
        ],
        string='5. Subcontractor Risk', compute='_compute_health_checks', store=True,
    )
    unpaid_subcontractor_amount = fields.Monetary(
        string='Unpaid Subcontractors', currency_field='currency_id',
        compute='_compute_health_checks', store=True,
    )

    # 6. Document Health
    document_health = fields.Selection(
        selection=[
            ('green', 'Green — All Required Documents Present'),
            ('yellow', 'Yellow — Some Missing'),
            ('red', 'Red — Critical Documents Missing'),
        ],
        string='6. Document Health', compute='_compute_health_checks', store=True,
    )
    missing_documents_count = fields.Integer(
        string='Missing Required Documents',
        compute='_compute_health_checks', store=True,
    )

    # 7. Site Custody Risk
    custody_health = fields.Selection(
        selection=[
            ('green', 'Green — All Custodies Settled'),
            ('yellow', 'Yellow — Some Overdue'),
            ('red', 'Red — Critical Overdue Custodies'),
        ],
        string='7. Site Custody Risk', compute='_compute_health_checks', store=True,
    )
    overdue_custody_count = fields.Integer(
        string='Overdue Custodies',
        compute='_compute_health_checks', store=True,
    )

    # ==============================
    # OVERALL RISK
    # ==============================
    overall_risk_score = fields.Float(
        string='Overall Risk Score',
        compute='_compute_overall_risk', store=True,
        help='0-100. Higher = more risk.',
    )
    overall_risk_level = fields.Selection(
        selection=[
            ('green', 'Low Risk — Project Healthy'),
            ('yellow', 'Medium Risk — Attention Needed'),
            ('red', 'High Risk — Immediate Action Required'),
        ],
        string='Overall Risk Level', compute='_compute_overall_risk', store=True,
    )
    action_required = fields.Text(
        string='Recommended Actions', compute='_compute_overall_risk', store=True,
    )

    # --- Audit ---
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='project_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='project_id.company_id', store=True,
    )
    notes = fields.Text(string='Auditor Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.flow.auditor'
                ) or _('New')
        return super().create(vals_list)

    # ==============================
    # COMPUTED: Health Checks
    # ==============================
    @api.depends('project_id')
    def _compute_health_checks(self):
        for audit in self:
            project = audit.project_id
            if not project:
                audit._reset_health_checks()
                continue

            # 1. Budget Health
            budget_pct = 0.0
            budget_est = getattr(project, 'total_boq_estimated_cost', None)
            budget_actual = getattr(project, 'total_boq_actual_cost', 0) or 0.0
            budget_committed = getattr(project, 'total_boq_committed_cost', 0) or 0.0
            if budget_est and budget_est > 0:
                actual_committed = budget_actual + budget_committed
                budget_pct = (actual_committed / project.total_boq_estimated_cost) * 100
                if budget_pct <= 95:
                    audit.budget_health = 'green'
                elif budget_pct <= 105:
                    audit.budget_health = 'yellow'
                else:
                    audit.budget_health = 'red'
            else:
                audit.budget_health = 'green'
            audit.budget_overrun_percent = round(budget_pct, 1)

            # 2. Schedule Health
            if project.planned_end_date:
                today = fields.Date.context_today(audit)
                remaining = (project.planned_end_date - today).days
                if remaining >= 0:
                    audit.schedule_health = 'green'
                    audit.schedule_days_behind = 0
                elif remaining > -30:
                    audit.schedule_health = 'yellow'
                    audit.schedule_days_behind = abs(remaining)
                else:
                    audit.schedule_health = 'red'
                    audit.schedule_days_behind = abs(remaining)
            else:
                audit.schedule_health = 'green'
                audit.schedule_days_behind = 0

            # 3. Billing Health
            billed = getattr(project, 'total_invoiced_amount', 0) or 0.0
            earned = getattr(project, 'total_poc_earned_revenue', 0) or 0.0
            if earned > 0:
                billing_gap = ((earned - billed) / earned) * 100
                if abs(billing_gap) <= 10:
                    audit.billing_health = 'green'
                elif abs(billing_gap) <= 25:
                    audit.billing_health = 'yellow'
                else:
                    audit.billing_health = 'red'
                audit.billing_gap_percent = round(billing_gap, 1)
            else:
                audit.billing_health = 'green'
                audit.billing_gap_percent = 0.0

            # 4. Collection Health
            collected = getattr(project, 'total_collected_amount', 0) or 0.0
            collection_gap = billed - collected
            if billed > 0 and collected > 0:
                if (collected / billed) >= 0.85:
                    audit.collection_health = 'green'
                elif (collected / billed) >= 0.60:
                    audit.collection_health = 'yellow'
                else:
                    audit.collection_health = 'red'
            elif billed <= 0:
                audit.collection_health = 'green'
            else:
                audit.collection_health = 'red'
            audit.collection_gap = collection_gap

            # 5. Subcontractor Risk
            sc_unpaid = 0.0
            if hasattr(project, 'total_subcontract_billed') and hasattr(project, 'total_subcontract_paid'):
                sc_unpaid = (project.total_subcontract_billed or 0.0) - (project.total_subcontract_paid or 0.0)
            if sc_unpaid <= 0:
                audit.subcontractor_health = 'green'
            elif sc_unpaid < (project.contract_value or 1) * 0.05:
                audit.subcontractor_health = 'yellow'
            else:
                audit.subcontractor_health = 'red'
            audit.unpaid_subcontractor_amount = sc_unpaid

            # 6. Document Health
            missing_docs = 0
            # Check project-level required documents
            if not project.contract_file:
                missing_docs += 1
            if not project.performance_bond_file:
                missing_docs += 1
            if not project.insurance_file:
                missing_docs += 1
            if not project.site_handover_file:
                missing_docs += 1
            audit.missing_documents_count = missing_docs
            if missing_docs <= 0:
                audit.document_health = 'green'
            elif missing_docs <= 2:
                audit.document_health = 'yellow'
            else:
                audit.document_health = 'red'

            # 7. Site Custody Risk
            overdue_count = self.env['construction.site.custody'].search_count([
                ('project_id', '=', project.id),
                ('state', '=', 'approved'),
                ('date_due', '<', fields.Date.context_today(audit)),
            ])
            audit.overdue_custody_count = overdue_count
            if overdue_count <= 0:
                audit.custody_health = 'green'
            elif overdue_count <= 2:
                audit.custody_health = 'yellow'
            else:
                audit.custody_health = 'red'

    def _reset_health_checks(self):
        self.budget_health = 'green'
        self.budget_overrun_percent = 0.0
        self.schedule_health = 'green'
        self.schedule_days_behind = 0
        self.billing_health = 'green'
        self.billing_gap_percent = 0.0
        self.collection_health = 'green'
        self.collection_gap = 0.0
        self.subcontractor_health = 'green'
        self.unpaid_subcontractor_amount = 0.0
        self.document_health = 'green'
        self.missing_documents_count = 0
        self.custody_health = 'green'
        self.overdue_custody_count = 0

    # ==============================
    # COMPUTED: Overall Risk
    # ==============================
    @api.depends(
        'budget_health', 'schedule_health', 'billing_health',
        'collection_health', 'subcontractor_health', 'document_health',
        'custody_health',
    )
    def _compute_overall_risk(self):
        for audit in self:
            score_map = {'green': 0, 'yellow': 5, 'red': 15}
            scores = [
                score_map.get(audit.budget_health, 0),
                score_map.get(audit.schedule_health, 0),
                score_map.get(audit.billing_health, 0),
                score_map.get(audit.collection_health, 0),
                score_map.get(audit.subcontractor_health, 0),
                score_map.get(audit.document_health, 0),
                score_map.get(audit.custody_health, 0),
            ]
            total = sum(scores)
            audit.overall_risk_score = min(100, total)

            if total <= 15:
                audit.overall_risk_level = 'green'
            elif total <= 50:
                audit.overall_risk_level = 'yellow'
            else:
                audit.overall_risk_level = 'red'

            # Generate recommended actions
            actions = []
            if audit.budget_health == 'red':
                actions.append(_('• Immediately review BOQ budget and control costs.'))
            elif audit.budget_health == 'yellow':
                actions.append(_('• Monitor budget closely; consider cost-saving measures.'))
            if audit.schedule_health == 'red':
                actions.append(_('• Develop recovery schedule; escalate delays to management.'))
            elif audit.schedule_health == 'yellow':
                actions.append(_('• Review schedule and identify critical path items.'))
            if audit.billing_health == 'red':
                actions.append(_('• Prepare and submit pending certificates immediately.'))
            if audit.collection_health == 'red':
                actions.append(_('• Escalate collections; consider legal action for overdue invoices.'))
            if audit.subcontractor_health == 'red':
                actions.append(_('• Verify subcontractor certificates and resolve payment delays.'))
            if audit.document_health == 'red':
                actions.append(_('• Complete missing required project documents.'))
            if audit.custody_health == 'red':
                actions.append(_('• Require immediate settlement of overdue site custodies.'))

            audit.action_required = '\n'.join(actions) if actions else _('No immediate action required.')

    def action_recompute(self):
        """Manually recompute all health checks."""
        self._compute_health_checks()
        self._compute_overall_risk()
        return True
