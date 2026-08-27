# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
from datetime import date
from dateutil.relativedelta import relativedelta

import logging
_logger = logging.getLogger(__name__)


class ConstructionCertificate(models.Model):
    _name = 'construction.certificate'
    _description = 'Client Progress Certificate'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'approved': 'ff_construction_ultimate.group_construction_project_manager',
        'invoiced': 'ff_construction_ultimate.group_construction_accountant',
        'paid': 'ff_construction_ultimate.group_construction_accountant',
        'rejected': 'ff_construction_ultimate.group_construction_project_manager',
        'cancelled': 'ff_construction_ultimate.group_construction_project_manager',
    }
    _check_company_auto = True
    _order = 'date desc, id desc'

    _financial_fields = frozenset({
        'project_id', 'contract_id', 'client_id', 'line_ids',
        'current_certified', 'previous_certified', 'retention_amount',
        'advance_id', 'advance_recovery', 'other_deductions',
        'tax_ids', 'tax_amount',
    })

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        required=True, ondelete='restrict', index=True, tracking=True,
    )
    contract_id = fields.Many2one(
        'construction.contract', string='Contract',
        domain="[('project_id', '=', project_id), ('contract_type', '=', 'client')]",
        ondelete='restrict', tracking=True, index=True,
        help='Client contract linked to this certificate.',
    )
    client_id = fields.Many2one(
        'res.partner', string='Client',
        related='project_id.client_id', store=True,
    )
    date = fields.Date(
        string='Certificate Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    period_from = fields.Date(string='Period From')
    period_to = fields.Date(string='Period To')

    line_ids = fields.One2many(
        'construction.certificate.line', 'certificate_id',
        string='Certificate Lines', copy=True,
    )

    # --- Progress ---
    previous_progress = fields.Float(
        string='Previous Progress %', digits=(5, 2), tracking=True,
        help='Accumulated progress before this certificate.',
    )
    current_progress = fields.Float(
        string='Current Progress %', digits=(5, 2), tracking=True,
        help='Accumulated progress including this certificate.',
    )

    # --- Financial ---
    contract_value = fields.Monetary(
        string='Contract Value', currency_field='currency_id',
        compute='_compute_contract_value', store=True,
    )
    previous_certified = fields.Monetary(
        string='Previously Certified', currency_field='currency_id',
        tracking=True,
        help='Total certified before this certificate.',
    )
    current_certified = fields.Monetary(
        string='Current Certified', currency_field='currency_id',
        tracking=True,
        help='Amount certified in this certificate only.',
    )
    gross_amount = fields.Monetary(
        string='Gross Amount', currency_field='currency_id',
        compute='_compute_amounts', store=True,
    )

    # --- Deductions ---
    retention_amount = fields.Monetary(
        string='Retention', currency_field='currency_id',
        compute='_compute_retention', store=True,
    )
    other_deductions = fields.Monetary(
        string='Other Deductions', currency_field='currency_id',
        tracking=True,
    )

    # --- Advance Recovery ---
    advance_recovery = fields.Monetary(
        string='Advance Recovery', currency_field='currency_id',
        tracking=True,
        help='Amount to recover from client advance payment in this certificate.',
    )
    advance_id = fields.Many2one(
        'construction.advance', string='Client Advance',
        domain="[('project_id', '=', project_id), "
               "('state', 'in', ['received', 'partially_recovered'])]",
        ondelete='restrict', check_company=True,
        help='The specific received advance recovered by this certificate.',
    )

    # --- Net ---
    net_amount = fields.Monetary(
        string='Net Amount', currency_field='currency_id',
        compute='_compute_amounts', store=True, tracking=True,
    )

    # --- Tax ---
    tax_amount = fields.Monetary(
        string='Tax', currency_field='currency_id',
    )
    tax_ids = fields.Many2many(
        'account.tax', string='Taxes',
        domain="[('company_id', '=', company_id), ('type_tax_use', '=', 'sale')]",
        tracking=True,
    )

    # --- Attachments (mandatory for approval) ---
    attachment_ids = fields.Many2many(
        'ir.attachment', string='Attachments',
        help='Technical report, site photos, or signed delivery note.',
    )
    message_attachment_count = fields.Integer(
        string='Attachment Count', compute='_compute_attachment_count',
    )

    # --- Accounting Links ---
    invoice_id = fields.Many2one(
        'account.move', string='Client Invoice', readonly=True,
        help='Outgoing invoice created from this certificate.',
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
    approved_by = fields.Many2one(
        'res.users', string='Approved By', tracking=True,
    )
    approved_date = fields.Datetime(string='Approved Date', tracking=True)
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('invoiced', 'Invoiced'),
            ('paid', 'Paid'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )
    notes = fields.Text(string='Notes')
    budget_override = fields.Boolean(
        string='Budget Override',
        help='Check to bypass budget block (requires Manager or CFO permission).',
    )

    _unique_cert_name = models.Constraint(
        'unique (name)',
        'Certificate reference must be unique.',
    )
    # DB-level guard against creating two invoices for the same certificate
    # (each certificate links to at most one account.move).
    _unique_invoice_link = models.Constraint(
        'unique (invoice_id)',
        'An invoice can only be linked to one certificate.',
    )

    # ==============================
    # COMPUTED
    # ==============================
    @api.depends('contract_id.revised_contract_value', 'project_id.contract_value')
    def _compute_contract_value(self):
        for rec in self:
            rec.contract_value = (
                rec.contract_id.revised_contract_value
                if rec.contract_id else rec.project_id.contract_value
            )

    @api.depends('current_certified', 'retention_amount', 'advance_recovery',
                 'other_deductions', 'tax_amount')
    def _compute_amounts(self):
        for rec in self:
            rec.gross_amount = rec.current_certified
            rec.net_amount = (
                rec.current_certified
                - rec.retention_amount
                - rec.advance_recovery
                - rec.other_deductions
                + rec.tax_amount
            )

    @api.depends('current_certified', 'project_id.retention_rate')
    def _compute_retention(self):
        for rec in self:
            retention_rate = rec.project_id.retention_rate or 0
            rec.retention_amount = rec.current_certified * retention_rate / 100

    @api.onchange('current_progress')
    def _onchange_current_progress(self):
        """When user enters progress %, auto-calculate the certified amount."""
        if self.contract_value and self.current_progress:
            progress_increment = self.current_progress - (self.previous_progress or 0)
            if progress_increment > 0:
                self.current_certified = self.contract_value * progress_increment / 100

    @api.onchange('current_certified')
    def _onchange_current_certified(self):
        """When user enters certified amount, auto-calculate the progress %."""
        if self.contract_value and self.current_certified:
            total_certified = (self.previous_certified or 0) + self.current_certified
            self.current_progress = total_certified / self.contract_value * 100

    @api.onchange('project_id', 'current_certified', 'advance_id')
    def _onchange_advance_recovery(self):
        """Recover one explicitly selected advance to prevent double counting."""
        if self.project_id and self.current_certified:
            if not self.advance_id:
                self.advance_id = self.env['construction.advance'].search([
                    ('project_id', '=', self.project_id.id),
                    ('state', 'in', ['received', 'partially_recovered']),
                    ('remaining_amount', '>', 0),
                ], order='date, id', limit=1)
            advance = self.advance_id
            self.advance_recovery = min(
                self.current_certified * advance.recovery_percent / 100,
                advance.remaining_amount,
            ) if advance else 0.0

    @api.depends('attachment_ids')
    def _compute_attachment_count(self):
        for rec in self:
            rec.message_attachment_count = 0
        real_ids = [rid for rid in self.ids if isinstance(rid, int)]
        if not real_ids:
            return
        # Use _read_group (Odoo 19) instead of deprecated read_group
        data = self.env['ir.attachment']._read_group(
            [('res_model', '=', 'construction.certificate'),
             ('res_id', 'in', real_ids)],
            ['res_id'], [])
        count_map = {d['res_id']: d['__count'] for d in data}
        for rec in self:
            if isinstance(rec.id, int):
                rec.message_attachment_count = count_map.get(rec.id, 0)

    # ==============================
    # ACTIONS
    # ==============================
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft certificates can be submitted.'))
            if not rec.project_id:
                raise UserError(_('Please select a project.'))
            if not rec.line_ids:
                raise UserError(_('Add at least one certificate line.'))
            rec.state = 'submitted'
            rec.message_post(body=_(
                'Certificate %(cert)s submitted for approval — Project %(project)s.',
                cert=rec.name, project=rec.project_id.name,
            ))
        return True

    @api.constrains('contract_id', 'project_id', 'company_id')
    def _check_contract_scope(self):
        for rec in self.filtered('contract_id'):
            if rec.contract_id.project_id != rec.project_id:
                raise ValidationError(_('The client contract must belong to the certificate project.'))
            if rec.contract_id.company_id != rec.company_id:
                raise ValidationError(_('The client contract must belong to the certificate company.'))
            if rec.contract_id.contract_type != 'client':
                raise ValidationError(_('Only client contracts can be linked to client certificates.'))

    def action_approve(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_project_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Project Manager can approve client certificates.'))

        # Batch-load attachments once for all certificates (avoid N+1 in loop)
        real_ids = [rid for rid in self.ids if isinstance(rid, int)]
        attachment_map = {}
        if real_ids:
            for att in self.env['ir.attachment'].search([
                ('res_model', '=', 'construction.certificate'),
                ('res_id', 'in', real_ids),
            ]):
                attachment_map.setdefault(att.res_id, self.env['ir.attachment'])
                attachment_map[att.res_id] |= att

        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted certificates can be approved.'))
            # Header certified amount must match the sum of certificate lines
            # so the generated invoice reconciles with net_amount.
            if rec.line_ids:
                lines_total = sum(rec.line_ids.mapped('current_amount'))
                if rec.currency_id.compare_amounts(
                    rec.current_certified, lines_total
                ) != 0:
                    raise UserError(_(
                        'Certificate current amount (%(header)s) does not match '
                        'the sum of its lines (%(lines)s). Correct the amounts '
                        'before approval.',
                        header=rec.current_certified, lines=lines_total,
                    ))
            if rec.advance_recovery and not rec.advance_id:
                raise UserError(_('Select the client advance to recover.'))
            if (
                rec.advance_id
                and rec.currency_id.compare_amounts(
                    rec.advance_recovery, rec.advance_id.remaining_amount
                ) > 0
            ):
                raise UserError(_('Advance recovery exceeds the selected advance balance.'))

            # Require attachments (use self.env, not sudo)
            rule_attachments = (
                attachment_map.get(rec.id, self.env['ir.attachment'])
                | rec.attachment_ids
            )
            if not rule_attachments:
                raise UserError(_(
                    'Please attach supporting documents before approving.\n'
                    'At minimum: progress photos, technical report, or signed delivery note.'
                ))
            self.env['construction.required.document.rule'].check_required_documents(
                rec, attachments=rule_attachments, amount=rec.net_amount,
            )

            rec.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
                'approved_date': fields.Datetime.now(),
            })
            rec.message_post(body=_(
                '✅ Certificate %(cert)s approved by %(user)s — Net: %(net)s',
                cert=rec.name, user=self.env.user.name, net=rec.net_amount,
            ))

            # ⭐ BOQ line progress auto-computed from quantity_done ÷ quantity_contract
            # (see _compute_progress_percent in boq_guard_construction_boq_line.py)

            # ⭐ Auto-create retention record for this certificate
            if rec.retention_amount > 0:
                release_date = False
                if rec.project_id.warranty_period_months:
                    release_date = fields.Date.context_today(rec) + relativedelta(
                        months=rec.project_id.warranty_period_months
                    )
                self.env['construction.retention'].create({
                    'project_id': rec.project_id.id,
                    'certificate_id': rec.id,
                    'amount': rec.retention_amount,
                    'release_date': release_date,
                    'state': 'held',
                })
                if release_date:
                    message = _(
                        '🔒 Retention of %(amount)s created — due for release on %(date)s.',
                        amount=rec.retention_amount, date=release_date,
                    )
                else:
                    message = _(
                        '🔒 Retention of %(amount)s created. Set the release date '
                        'before releasing it.', amount=rec.retention_amount,
                    )
                rec.message_post(body=message)

            # ⭐ Apply advance recovery — invalidate advance computed fields
            if rec.advance_recovery > 0:
                advances = rec.advance_id
                if advances:
                    self.env.add_to_compute(
                        self.env['construction.advance']._fields['recovered_amount'],
                        advances,
                    )
                    self.env.add_to_compute(
                        self.env['construction.advance']._fields['remaining_amount'],
                        advances,
                    )
                    # Recompute then advance workflow state explicitly
                    advances._compute_recovered()
                    advances._sync_recovery_state()
                rec.message_post(body=_(
                    '💵 Advance recovery of %(amount)s applied.',
                    amount=rec.advance_recovery,
                ))

        return True

    def action_create_invoice(self):
        """Create client invoice (out_invoice) from approved certificate."""
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can create certificate invoices.'))
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Certificate must be approved before creating invoice.'))
            if rec.invoice_id:
                raise UserError(_('Invoice %s already exists.', rec.invoice_id.name))
            if not rec.project_id.client_id:
                raise UserError(_('Project has no client assigned.'))

            company = rec.company_id or self.env.company
            retention_account = company.construction_client_retention_account_id
            advance_account = company.construction_client_advance_account_id
            deduction_account = company.construction_client_deduction_account_id
            if rec.retention_amount and not retention_account:
                raise UserError(_('Configure the Client Retention Receivable Account before invoicing.'))
            if rec.advance_recovery and not advance_account:
                raise UserError(_('Configure the Client Advance Liability Account before invoicing.'))
            if rec.other_deductions and not deduction_account:
                raise UserError(_('Configure the Client Other Deductions Account before invoicing.'))

            # Build one invoice line per certificate line (linked to BOQ)
            invoice_line_vals = []
            for line in rec.line_ids:
                product = line.boq_line_id.product_id
                income_account = (
                    product.with_company(company).property_account_income_id
                    if product else False
                ) or company.construction_progress_income_account_id
                if not income_account:
                    raise UserError(_(
                        'Configure an income account on product "%(product)s" or '
                        'set the Construction Progress Income Account.',
                        product=product.display_name if product else line.description,
                    ))
                # Default to configured construction sale tax when none selected
                line_taxes = rec.tax_ids
                if not line_taxes and company.construction_default_sale_tax_id:
                    line_taxes = company.construction_default_sale_tax_id
                invoice_line_vals.append((0, 0, {
                    'name': line.description or _('Certificate %(cert)s — Line %(seq)s',
                                                  cert=rec.name, seq=line.sequence),
                    'quantity': line.current_qty or 1,
                    'price_unit': line.unit_price or (line.current_amount / (line.current_qty or 1)
                                 if line.current_qty else line.current_amount),
                    'product_id': product.id if product else False,
                    'account_id': income_account.id,
                    'analytic_distribution': (
                        {str(rec.project_id.analytic_account_id.id): 100}
                        if rec.project_id.analytic_account_id else {}
                    ),
                    'project_id': rec.project_id.id,
                    'boq_line_id': line.boq_line_id.id,
                    'tax_ids': [(6, 0, line_taxes.ids)],
                }))

            if not invoice_line_vals:
                # Fallback: single line for full amount
                income_account = company.construction_progress_income_account_id
                if not income_account:
                    raise UserError(_('Configure the Construction Progress Income Account.'))
                fallback_taxes = rec.tax_ids
                if not fallback_taxes and company.construction_default_sale_tax_id:
                    fallback_taxes = company.construction_default_sale_tax_id
                invoice_line_vals = [(0, 0, {
                    'name': _('Progress Certificate %(cert)s — %(project)s',
                             cert=rec.name, project=rec.project_id.name),
                    'quantity': 1,
                    'price_unit': rec.current_certified,
                    'account_id': income_account.id,
                    'analytic_distribution': (
                        {str(rec.project_id.analytic_account_id.id): 100}
                        if rec.project_id.analytic_account_id else {}
                    ),
                    'project_id': rec.project_id.id,
                    'tax_ids': [(6, 0, fallback_taxes.ids)],
                })]

            deduction_specs = (
                (rec.retention_amount, _('Retention withheld — %s', rec.name), retention_account),
                (rec.advance_recovery, _('Advance recovery — %s', rec.name), advance_account),
                (rec.other_deductions, _('Other deductions — %s', rec.name), deduction_account),
            )
            for amount, label, account in deduction_specs:
                if amount:
                    invoice_line_vals.append((0, 0, {
                        'name': label,
                        'quantity': 1,
                        'price_unit': -amount,
                        'account_id': account.id,
                        'tax_ids': False,
                        'project_id': rec.project_id.id,
                    }))

            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': rec.client_id.id,
                'invoice_date': rec.date,
                'ref': rec.name,
                'company_id': company.id,
                'currency_id': rec.currency_id.id,
                'project_id': rec.project_id.id,
                'invoice_line_ids': invoice_line_vals,
            }
            invoice = self.env['account.move'].with_company(company).create(invoice_vals)
            rec.with_context(construction_financial_update=True).write({
                'tax_amount': invoice.amount_tax,
            })
            expected_total = rec.net_amount
            if rec.currency_id.compare_amounts(invoice.amount_total, expected_total) != 0:
                raise ValidationError(_(
                    'Invoice total (%(invoice)s) does not match certificate net amount (%(certificate)s).',
                    invoice=invoice.amount_total, certificate=expected_total,
                ))

            rec.write({'invoice_id': invoice.id, 'state': 'invoiced'})
            rec.message_post(body=_(
                'Client invoice %(inv)s created for certificate %(cert)s.\n'
                'Gross billing: %(gross)s | Advance recovery to settle: %(adv)s | '
                'Retention held: %(ret)s',
                inv=invoice.name, cert=rec.name,
                gross=rec.current_certified, adv=rec.advance_recovery,
                ret=rec.retention_amount,
            ))

            return {
                'type': 'ir.actions.act_window',
                'name': _('Client Invoice'),
                'res_model': 'account.move',
                'res_id': invoice.id,
                'view_mode': 'form',
                'target': 'current',
            }

    def action_reject(self):
        for rec in self:
            if rec.state not in ('submitted',):
                raise UserError(_('Only submitted certificates can be rejected.'))
            rec.state = 'rejected'
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ('invoiced', 'paid'):
                raise UserError(_('Cannot cancel an invoiced or paid certificate.'))
            # Remove any retention still in 'held' created by this certificate
            # so it cannot be released later for work that was never invoiced.
            orphan_retentions = self.env['construction.retention'].search([
                ('certificate_id', '=', rec.id),
                ('state', '=', 'held'),
            ])
            if orphan_retentions:
                orphan_retentions.unlink()
                rec.message_post(body=_(
                    '🗑️ Linked held retention(s) removed because the certificate was cancelled.',
                ))
            rec.state = 'cancelled'
        return True

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state not in ('rejected',):
                raise UserError(_('Only rejected certificates can be reset.'))
            rec.state = 'draft'
        return True

    @api.model_create_multi
    def create(self, vals_list):
        target_states = []
        for vals in vals_list:
            target_states.append(vals.pop('state', 'draft'))
            vals['state'] = 'draft'
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.certificate'
                ) or _('New')
        records = super().create(vals_list)
        for record, target_state in zip(records, target_states):
            if target_state != 'draft':
                record.write({'state': target_state})
        return records

    def write(self, vals):
        if not self.env.user.has_group('base.group_system'):
            if self._financial_fields.intersection(vals) and not (
                self.env.context.get('construction_financial_update')
                and self.env.user.has_group(
                    'ff_construction_ultimate.group_construction_accountant'
                )
            ):
                locked = self.filtered(lambda rec: rec.state not in ('draft', 'submitted'))
                if locked:
                    raise AccessError(_('Approved or invoiced certificates cannot be financially modified.'))
            target_state = vals.get('state')
            if target_state:
                required_group = {
                    'approved': 'ff_construction_ultimate.group_construction_project_manager',
                    'invoiced': 'ff_construction_ultimate.group_construction_accountant',
                    'paid': 'ff_construction_ultimate.group_construction_accountant',
                    'rejected': 'ff_construction_ultimate.group_construction_project_manager',
                    'cancelled': 'ff_construction_ultimate.group_construction_project_manager',
                }.get(target_state)
                if required_group and not self.env.user.has_group(required_group):
                    raise AccessError(_('You are not allowed to move certificates to this state.'))
        return super().write(vals)

    @api.onchange('project_id', 'contract_id')
    def _onchange_project_contract(self):
        if not self.project_id:
            self.line_ids = [(5, 0, 0)]
            return

        domain = [('project_id', '=', self.project_id.id), ('state', 'in', ('approved', 'invoiced', 'paid'))]
        if self.contract_id:
            domain.append(('contract_id', '=', self.contract_id.id))
        prev_cert = self.env['construction.certificate'].search(domain, order='date desc, id desc', limit=1)

        lines = []
        for boq in self.project_id.boq_line_ids.filtered(lambda l: not l.section):
            previous_qty = 0.0
            if prev_cert:
                prev_line = prev_cert.line_ids.filtered(lambda l: l.boq_line_id.id == boq.id)
                if prev_line:
                    previous_qty = prev_line[:1].cumulative_qty

            lines.append((0, 0, {
                'boq_line_id': boq.id,
                'description': boq.name,
                'unit_price': boq.unit_sale_price,
                'previous_qty': previous_qty,
                'current_qty': 0.0,
            }))
        self.line_ids = [(5, 0, 0)] + lines

    @api.constrains('current_progress', 'previous_progress')
    def _check_progress(self):
        for rec in self:
            if rec.current_progress < rec.previous_progress:
                raise ValidationError(_(
                    'Current progress (%(cur)s%%) cannot be less than previous (%(prev)s%%).',
                    cur=rec.current_progress, prev=rec.previous_progress,
                ))
            if rec.current_progress > 100:
                raise ValidationError(_('Progress cannot exceed 100%.'))


class ConstructionCertificateLine(models.Model):
    _name = 'construction.certificate.line'
    _description = 'Client Certificate Line'
    _order = 'sequence, id'

    certificate_id = fields.Many2one(
        'construction.certificate', string='Certificate',
        required=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='certificate_id.company_id', store=True, index=True,
    )
    sequence = fields.Integer(default=10)
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        ondelete='set null', index=True,
        help='Link this certificate line to a BOQ item.',
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        ondelete='restrict',
    )
    description = fields.Char(string='Description', required=True)
    previous_qty = fields.Float(
        string='Previous Qty', digits='Product Unit of Measure',
    )
    current_qty = fields.Float(
        string='Current Qty', digits='Product Unit of Measure',
    )
    cumulative_qty = fields.Float(
        string='Cumulative Qty', digits='Product Unit of Measure',
        compute='_compute_cumulative_qty', store=True,
    )
    unit_price = fields.Monetary(
        string='Unit Price', currency_field='currency_id',
    )
    current_amount = fields.Monetary(
        string='Current Amount', currency_field='currency_id',
        compute='_compute_current_amount', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='certificate_id.currency_id',
    )

    @api.depends('previous_qty', 'current_qty')
    def _compute_cumulative_qty(self):
        for line in self:
            line.cumulative_qty = line.previous_qty + line.current_qty

    @api.depends('current_qty', 'unit_price')
    def _compute_current_amount(self):
        for line in self:
            line.current_amount = line.current_qty * line.unit_price

    @api.model_create_multi
    def create(self, vals_list):
        certificates = self.env['construction.certificate'].browse(
            [vals.get('certificate_id') for vals in vals_list if vals.get('certificate_id')]
        )
        if any(certificate.state != 'draft' for certificate in certificates):
            raise UserError(_('Certificate lines can only be added in draft state.'))
        return super().create(vals_list)

    def write(self, vals):
        if any(line.certificate_id.state != 'draft' for line in self):
            raise UserError(_('Certificate lines cannot be changed after submission.'))
        return super().write(vals)

    def unlink(self):
        if any(line.certificate_id.state != 'draft' for line in self):
            raise UserError(_('Certificate lines cannot be deleted after submission.'))
        return super().unlink()

    @api.constrains('boq_line_id', 'cost_code_id', 'certificate_id')
    def _check_line_scope(self):
        for line in self:
            certificate = line.certificate_id
            if line.boq_line_id and line.boq_line_id.project_id != certificate.project_id:
                raise ValidationError(_('The BOQ line must belong to the certificate project.'))
            if line.cost_code_id and line.cost_code_id.company_id != certificate.company_id:
                raise ValidationError(_('The cost code must belong to the certificate company.'))
