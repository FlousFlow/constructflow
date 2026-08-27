# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # --- Construction Flag ---
    is_construction_project = fields.Boolean(
        string='Is Construction Project',
        default=False,
    )

    # --- Construction Code ---
    construction_project_code = fields.Char(
        string='Construction Code',
    )

    # --- Analytic Account Link ---
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Construction Analytic Account',
        domain="[('company_id', '=', company_id)]",
        help='Analytic account for this construction project. '
             'Required for BOQ and cost control.',
    )

    # --- Sites ---
    site_ids = fields.One2many(
        'construction.site', 'project_id',
        string='Construction Sites',
    )
    stock_location_id = fields.Many2one(
        'stock.location', string='Project Stock Location',
        check_company=True, ondelete='restrict',
        domain="[('company_id', '=', company_id), ('usage', '=', 'internal')]",
        help='Default internal stock location used by construction sites on this project.',
    )

    # --- Project Manager ---
    project_manager_id = fields.Many2one(
        'res.users', string='Construction Project Manager',
        domain="[('share', '=', False)]",
    )

    # --- Contract ---
    contract_value = fields.Monetary(
        string='Contract Value',
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    planned_start_date = fields.Date(
        string='Planned Start Date',
    )
    planned_end_date = fields.Date(
        string='Planned End Date',
    )
    client_id = fields.Many2one(
        'res.partner', string='Client',
        domain="[('company_id', '=', company_id)]",
    )
    retention_rate = fields.Float(
        string='Retention Rate (%)',
    )
    advance_payment_rate = fields.Float(
        string='Advance Payment Rate (%)',
    )

    # --- Egyptian-Specific Contract Dates ---
    contract_signing_date = fields.Date(
        string='Contract Signing Date',
        help='Date the contract was formally signed.',
    )
    site_handover_date = fields.Date(
        string='Site Handover Date',
        help='Date the site was handed over to the contractor.',
    )
    initial_delivery_date = fields.Date(
        string='Initial Delivery Date',
        help='Provisional/initial handover date.',
    )
    final_delivery_date = fields.Date(
        string='Final Delivery Date',
        help='Final handover date after warranty.',
    )
    project_duration_days = fields.Integer(
        string='Duration (Days)',
        compute='_compute_project_duration', store=True,
    )

    # --- Egyptian-Specific Parties ---
    consultant_id = fields.Many2one(
        'res.partner', string='Consultant / Supervisor',
        domain="[('company_id', '=', company_id)]",
        help='The engineering consultant or owner representative '
             'who supervises the project technically. '
             'This is the third party between the owner and the contractor.',
    )

    # --- Egyptian-Specific Financial Terms ---
    warranty_period_months = fields.Integer(
        string='Warranty Period (Months)',
        help='Warranty/maintenance period in months.',
    )

    # --- Project Documents (Egyptian Contract Requirements) ---
    contract_file = fields.Binary(
        string='Signed Contract', attachment=True,
        help='Upload the signed contract document.',
    )
    contract_filename = fields.Char(string='Contract Filename')
    performance_bond_file = fields.Binary(
        string='Performance Bond', attachment=True,
        help='Letter of guarantee or performance bond cheque.',
    )
    performance_bond_filename = fields.Char(string='Bond Filename')
    guarantee_check_ids = fields.One2many(
        'construction.guarantee.check', 'project_id',
        string='Guarantee Checks',
    )
    insurance_file = fields.Binary(
        string='Insurance Certificate', attachment=True,
        help='Project insurance certificate.',
    )
    insurance_filename = fields.Char(string='Insurance Filename')
    site_handover_file = fields.Binary(
        string='Site Handover Minutes', attachment=True,
        help='Site handover document signed by client and contractor.',
    )
    site_handover_filename = fields.Char(string='Handover Filename')

    # --- Budget Control ---
    budget_control_policy = fields.Selection(
        selection=[
            ('no_control', 'No Control'),
            ('warning_only', 'Warning Only'),
            ('block_over_budget', 'Block Over Budget'),
            ('manager_approval', 'Manager Approval Required'),
        ],
        string='Budget Control Policy',
        default='warning_only',
        required=True,
    )
    budget_tolerance_percent = fields.Float(
        string='Budget Tolerance (%)',
        default=0.0,
        help='Allowed percentage over budget before control triggers.',
    )

    # --- Project Construction State ---
    construction_state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('active', 'Active'),
            ('suspended', 'Suspended'),
            ('completed', 'Completed'),
            ('closed', 'Closed'),
        ],
        string='Construction State',
        default='draft',
        required=True,
    )

    # --- Material Issues (صرف مواد الموقع) ---
    material_issue_ids = fields.One2many(
        'construction.material.issue', 'project_id',
        string='Material Issues',
        domain="[('state', '!=', 'cancelled')]",
    )
    material_issue_count = fields.Integer(
        string='Material Issue Count',
        compute='_compute_material_issue_count',
    )

    @api.depends('material_issue_ids')
    def _compute_material_issue_count(self):
        for rec in self:
            rec.material_issue_count = len(rec.material_issue_ids)

    def action_open_material_issues(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Material Issues'),
            'res_model': 'construction.material.issue',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {
                'default_project_id': self.id,
                'default_site_id': self.site_ids[:1].id if self.site_ids else False,
            },
            'target': 'current',
        }

    certificate_ids = fields.One2many(
        'construction.certificate', 'project_id',
        string='Client Certificates',
    )
    subcontract_certificate_ids = fields.One2many(
        'construction.subcontract.certificate', 'project_id',
        string='Subcontract Certificates',
    )
    @api.constrains('is_construction_project', 'analytic_account_id', 'construction_state')
    def _check_analytic_account(self):
        for rec in self:
            if rec.is_construction_project and not rec.analytic_account_id and rec.construction_state != 'draft':
                raise ValidationError(
                    _('Construction projects must have an analytic account '
                      'before using BOQ or cost control. '
                      'Move the project out of draft state or create an analytic account.')
                )

    @api.constrains('planned_start_date', 'planned_end_date')
    def _check_project_dates(self):
        for rec in self:
            if rec.planned_start_date and rec.planned_end_date and rec.planned_start_date > rec.planned_end_date:
                raise ValidationError(_('Planned start date must be before planned end date.'))

    @api.constrains('retention_rate', 'advance_payment_rate')
    def _check_rates(self):
        for rec in self:
            if rec.retention_rate and (rec.retention_rate < 0 or rec.retention_rate > 100):
                raise ValidationError(_('Retention rate must be between 0 and 100.'))
            if rec.advance_payment_rate and (rec.advance_payment_rate < 0 or rec.advance_payment_rate > 100):
                raise ValidationError(_('Advance payment rate must be between 0 and 100.'))

    @api.constrains('contract_value')
    def _check_contract_value(self):
        for rec in self:
            if rec.contract_value and rec.contract_value < 0:
                raise ValidationError(_('Contract value cannot be negative.'))

    @api.depends('planned_start_date', 'planned_end_date')
    def _compute_project_duration(self):
        for rec in self:
            if rec.planned_start_date and rec.planned_end_date:
                rec.project_duration_days = (rec.planned_end_date - rec.planned_start_date).days

    # --- State Change Notifications ---
    def write(self, vals):
        if (
            vals.get('construction_state')
            and any(self.mapped('is_construction_project'))
            and not self.env.is_superuser()
            and not self.env.user.has_group('base.group_system')
            and not self.env.user.has_group(
                'ff_construction_ultimate.group_construction_project_manager'
            )
        ):
            raise AccessError(_(
                'Only a Construction Project Manager can change the project workflow state.'
            ))
        res = super().write(vals)
        new_state = vals.get('construction_state')
        if new_state in ('completed', 'closed', 'suspended'):
            for project in self:
                if not project.is_construction_project:
                    continue
                self._notify_project_closure(project, new_state)
        return res

    def _notify_project_closure(self, project, new_state):
        """Notify managers about guarantee checks when project closes."""
        state_label = dict(self._fields['construction_state'].selection).get(new_state, new_state)

        # Check for performance bond file
        has_bond = bool(project.performance_bond_file)
        # Check for active guarantee checks
        active_checks = self.env['construction.guarantee.check'].search([
            ('project_id', '=', project.id),
            ('state', 'in', ['draft', 'active']),
        ])

        if not has_bond and not active_checks:
            return

        # Build notification message
        parts = [_(
            'Project "%(project)s" status changed to "%(state)s".',
            project=project.name, state=state_label,
        )]

        if has_bond:
            parts.append(_(
                '📎 Active guarantee checks exist on this project — review for recovery.'
            ))

        if active_checks:
            check_list = '\n'.join(
                f'• {c.name} — {c.bank_name or "?"} — {c.amount:,.2f}'
                + (f' (expires {c.date_expiry})' if c.date_expiry else '')
                for c in active_checks
            )
            parts.append(_(
                '💵 %(count)s active guarantee check(s):\n%(checks)s\n\n'
                'Please follow up on recovery/cancellation of guarantee checks.',
                count=len(active_checks), checks=check_list,
            ))

        project.message_post(
            body='\n\n'.join(parts),
            message_type='notification',
            subtype_xmlid='mail.mt_comment',
        )

    @api.constrains('company_id')
    def _check_company(self):
        for rec in self:
            domains = [
                ('site_ids', 'Construction sites'),
            ]
            for field, label in domains:
                for record in rec[field]:
                    if record.company_id != rec.company_id:
                        raise ValidationError(
                            _('%s must belong to the same company as the project.', label)
                        )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # Check both vals and default context for construction flag
            is_construction = vals.get('is_construction_project') or self.env.context.get('default_is_construction_project')
            if is_construction:
                company_id = vals.get('company_id', self.env.company.id)
                vals.setdefault('company_id', company_id)
                project_name = vals.get('name', _('Construction Project'))
                if isinstance(project_name, dict):
                    project_name = project_name.get('en_US', list(project_name.values())[0] if project_name else _('Construction Project'))

                # 1. Auto-create analytic account
                if not vals.get('analytic_account_id'):
                    plan = self.env['account.analytic.plan'].search([], limit=1)
                    if not plan:
                        plan = self.env['account.analytic.plan'].create({
                            'name': _('Construction Projects'),
                        })
                    analytic = self.env['account.analytic.account'].create({
                        'name': project_name,
                        'company_id': company_id,
                        'plan_id': plan.id,
                    })
                    vals['analytic_account_id'] = analytic.id

        projects = super().create(vals_list)
        for project in projects.filtered(
            lambda rec: rec.is_construction_project and not rec.stock_location_id
        ):
            main_stock = self.env['stock.warehouse'].search([
                ('company_id', '=', project.company_id.id),
            ], limit=1).lot_stock_id
            location = self.env['stock.location'].create({
                'name': project.name,
                'usage': 'internal',
                'location_id': main_stock.id if main_stock else False,
                'company_id': project.company_id.id,
            })
            project.stock_location_id = location
        return projects

    # ================================================================
    # QUICK ACTIONS (used by Egyptian form view header buttons)
    # ================================================================

    def action_activate(self):
        for rec in self:
            if rec.construction_state != 'draft':
                raise ValidationError(_('Only draft construction projects can be activated.'))
            if rec.is_construction_project and not rec.analytic_account_id:
                raise ValidationError(_('Please set an analytic account before activating.'))
            rec.construction_state = 'active'
        return True

    def action_suspend(self):
        for rec in self:
            if rec.construction_state != 'active':
                raise ValidationError(_('Only active projects can be suspended.'))
            rec.construction_state = 'suspended'
        return True

    def action_resume(self):
        for rec in self:
            if rec.construction_state != 'suspended':
                raise ValidationError(_('Only suspended projects can be resumed.'))
            rec.construction_state = 'active'
        return True

    def action_complete(self):
        for rec in self:
            if rec.construction_state not in ('active', 'suspended'):
                raise ValidationError(_('Only active or suspended projects can be completed.'))
            outstanding = self.env['construction.advance'].search([
                ('project_id', '=', rec.id),
                ('state', 'in', ('approved', 'received', 'partially_recovered')),
                ('remaining_amount', '>', 0),
            ])
            if outstanding:
                raise UserError(_(
                    'Cannot complete the project while advance(s) are still '
                    'unrecovered: %(advances)s. Recover the advance before '
                    'completing the project.',
                    advances=', '.join(outstanding.mapped('name')),
                ))
            rec.construction_state = 'completed'
        return True

    def action_close(self):
        for rec in self:
            if rec.construction_state != 'completed':
                raise ValidationError(_('Only completed projects can be closed.'))
            rec.construction_state = 'closed'
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.construction_state == 'closed':
                raise ValidationError(_('Closed projects cannot be reset to draft.'))
            rec.construction_state = 'draft'
        return True

    def action_view_boq(self):
        self.ensure_one()
        domain = [('project_id', '=', self.id)]
        return {
            'type': 'ir.actions.act_window',
            'name': _('BOQ Lines'),
            'res_model': 'construction.boq.line',
            'view_mode': 'list,form',
            'domain': domain,
            'context': {'default_project_id': self.id},
        }

    def action_open_material_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Material Requests'),
            'res_model': 'construction.material.request',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_open_custodies(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Site Custodies'),
            'res_model': 'construction.site.custody',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_open_subcontracts(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Subcontracts'),
            'res_model': 'construction.subcontract',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def open_analytic_account(self):
        """Open the analytic account of this project showing its entries."""
        self.ensure_one()
        if not self.analytic_account_id:
            return {'type': 'ir.actions.act_window_close'}
        return {
            'type': 'ir.actions.act_window',
            'name': _('Analytic Account — %s') % self.name,
            'res_model': 'account.analytic.line',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('account_id', '=', self.analytic_account_id.id)],
            'context': {
                'default_account_id': self.analytic_account_id.id,
                'search_default_group_date': 1,
            },
        }
