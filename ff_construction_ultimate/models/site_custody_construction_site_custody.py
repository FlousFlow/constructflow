# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionSiteCustody(models.Model):
    _name = 'construction.site.custody'
    _description = 'Site Custody / Advance'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'approved': 'ff_construction_ultimate.group_construction_project_manager',
        'paid': 'ff_construction_ultimate.group_construction_accountant',
        'partially_settled': 'ff_construction_ultimate.group_construction_accountant',
        'settled': 'ff_construction_ultimate.group_construction_accountant',
        'overdue': 'ff_construction_ultimate.group_construction_accountant',
    }
    _check_company_auto = True
    _order = 'date_request desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='restrict', check_company=True,
    )
    site_id = fields.Many2one(
        'construction.site', string='Site',
        domain="[('project_id', '=', project_id)]",
        ondelete='restrict', check_company=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='project_id.analytic_account_id', store=True,
    )
    partner_id = fields.Many2one(
        'res.partner', string='Responsible Person',
        required=True,
        ondelete='restrict',
        index=True,
    )
    requested_by_id = fields.Many2one(
        'res.users', string='Requested By',
        default=lambda self: self.env.user,
    )
    approved_by_id = fields.Many2one(
        'res.users', string='Approved By',
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='company_id.currency_id',
    )
    requested_amount = fields.Monetary(
        string='Requested Amount', required=True,
        currency_field='currency_id',
        tracking=True,
    )
    approved_amount = fields.Monetary(
        string='Approved Amount',
        currency_field='currency_id',
        tracking=True,
    )
    paid_amount = fields.Monetary(
        string='Paid Amount',
        currency_field='currency_id',
        compute='_compute_paid_amount', store=True,
    )
    settled_amount = fields.Monetary(
        string='Settled Amount',
        currency_field='currency_id',
        compute='_compute_settled_amount', store=True,
    )
    remaining_amount = fields.Monetary(
        string='Remaining Amount',
        currency_field='currency_id',
        compute='_compute_remaining', store=True,
    )
    date_request = fields.Date(
        string='Request Date', required=True,
        default=fields.Date.context_today,
        index=True,
    )
    date_due = fields.Date(
        string='Settlement Due Date',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('paid', 'Paid'),
            ('partially_settled', 'Partially Settled'),
            ('settled', 'Settled'),
            ('overdue', 'Overdue'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )
    line_ids = fields.One2many(
        'construction.site.custody.settlement.line', 'custody_id',
        string='Settlement Lines',
    )
    attachment_count = fields.Integer(
        string='Attachments', compute='_compute_attachment_count',
    )
    notes = fields.Text(
        string='Notes',
    )

    # --- Payment Configuration ---
    payment_journal_id = fields.Many2one(
        'account.journal', string='Payment Journal',
        check_company=True,
        domain="[('company_id', '=', company_id), ('type', 'in', ['cash', 'bank'])]",
        help='Journal used for the custody payment entry.',
    )
    payment_account_id = fields.Many2one(
        'account.account', string='Source Account',
        check_company=True,
        domain="[('company_ids', 'in', company_id), "
               "('account_type', 'in', ['asset_cash', 'asset_current'])]",
        help='Account from which money is paid (Cash, Bank). Credited in journal entry.',
    )
    payment_move_id = fields.Many2one(
        'account.move', string='Payment Entry',
        readonly=True,
        help='Journal entry created when custody is paid.',
    )

    @api.depends('settled_amount', 'paid_amount')
    def _compute_remaining(self):
        for rec in self:
            rec.remaining_amount = rec.paid_amount - rec.settled_amount

    @api.depends('payment_move_id.state', 'payment_move_id.amount_total',
                 'approved_amount', 'state')
    def _compute_paid_amount(self):
        """Paid amount from posted payment entry or approved settlements."""
        for rec in self:
            if rec.payment_move_id and rec.payment_move_id.state == 'posted':
                rec.paid_amount = rec.payment_move_id.amount_total
            elif rec.state in ('paid', 'partially_settled', 'settled'):
                rec.paid_amount = rec.approved_amount
            else:
                rec.paid_amount = 0.0

    @api.depends('line_ids.state', 'line_ids.amount')
    def _compute_settled_amount(self):
        for rec in self:
            rec.settled_amount = sum(
                rec.line_ids.filtered(
                    lambda l: l.state == 'approved'
                ).mapped('amount')
            )

    # Non-stored, recomputed on read via _read_group over ir.attachment.
    # No direct field dependency (there is no attachment_ids field on this model).
    @api.depends('message_ids')
    def _compute_attachment_count(self):
        for rec in self:
            rec.attachment_count = 0
        real_ids = [rid for rid in self.ids if isinstance(rid, int)]
        if not real_ids:
            return
        data = self.env['ir.attachment']._read_group(
            [('res_model', '=', 'construction.site.custody'),
             ('res_id', 'in', real_ids)],
            ['res_id'], [])
        count_map = {d['res_id']: d['__count'] for d in data}
        for rec in self:
            if isinstance(rec.id, int):
                rec.attachment_count = count_map.get(rec.id, 0)

    @api.constrains(
        'project_id', 'site_id', 'company_id',
        'payment_journal_id', 'payment_account_id',
    )
    def _check_project_and_company_scope(self):
        for rec in self:
            if rec.project_id and rec.project_id.company_id != rec.company_id:
                raise ValidationError(_('The custody project must belong to the custody company.'))
            if rec.site_id and rec.site_id.project_id != rec.project_id:
                raise ValidationError(_('The custody site must belong to the selected project.'))
            if rec.payment_journal_id and rec.payment_journal_id.company_id != rec.company_id:
                raise ValidationError(_('The payment journal must belong to the custody company.'))
            if rec.payment_account_id and rec.company_id not in rec.payment_account_id.company_ids:
                raise ValidationError(_('The payment account must be available to the custody company.'))

    def action_view_attachments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Attachments'),
            'res_model': 'ir.attachment',
            'view_mode': 'list,form',
            'domain': [
                ('res_model', '=', 'construction.site.custody'),
                ('res_id', '=', self.id),
            ],
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.site.custody'
                ) or _('New')
        return super().create(vals_list)

    # --- Actions ---
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft custodies can be submitted.'))
            if not rec.project_id:
                raise UserError(_('Please select a project before submitting.'))
            rec.state = 'submitted'

    def action_approve(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_project_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Project Manager can approve custody requests.'))
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted custodies can be approved.'))
            if not rec.approved_amount:
                rec.approved_amount = rec.requested_amount
            rec.approved_by_id = self.env.user.id
            rec.state = 'approved'

    def action_register_payment(self):
        """Create draft journal entry and redirect to it for accountant review.

        Entry structure:
          Dr  Custody Advance Account (from company config or fallback)
          Cr  Source Account (cash/bank — user-selected or picked by accountant)

        The accountant can adjust accounts and post from the journal entry form.
        """
        self.ensure_one()
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can register custody payments.'))
        if self.state != 'approved':
            raise UserError(_('Custody must be approved before payment.'))
        if not self.approved_amount or self.approved_amount <= 0:
            raise UserError(_('Approved amount must be greater than zero.'))

        advance_account = self.company_id.custody_advance_account_id
        if not advance_account:
            raise UserError(_(
                'No custody advance account found.\n'
                'Configure "Custody Advance Account" in Company Settings.'
            ))

        # Resolve journal
        journal = (
            self.payment_journal_id
            or self.company_id.custody_payment_journal_id
            or self.env['account.journal'].search([
                ('type', 'in', ['cash', 'bank']),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
        )
        if not journal:
            raise UserError(_('No payment journal found. Please configure one.'))

        # Create the account.payment
        project_name = self.project_id.name if self.project_id else ''
        payment = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_id.id,
            'amount': self.approved_amount,
            'date': self.date_request or fields.Date.context_today(self),
            'journal_id': journal.id,
            'destination_account_id': advance_account.id,
            'memo': _('Custody Disbursement: %(name)s - Project: %(project)s',
                      name=self.name, project=project_name),
        })
        payment.action_post()

        self.write({
            'payment_move_id': payment.move_id.id,
            'state': 'paid',
        })

        self.message_post(body=_(
            'Payment registered and posted: %(payment)s. Custody state changed to Paid.',
            payment=payment.name,
        ))

        # Redirect to payment form
        return {
            'type': 'ir.actions.act_window',
            'name': _('Custody Payment'),
            'res_model': 'account.payment',
            'res_id': payment.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_confirm_payment(self):
        """Mark custody as paid after accountant posts the journal entry."""
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Only approved custodies can be confirmed as paid.'))
            if not rec.payment_move_id:
                raise UserError(_('No payment entry found. Create payment first.'))
            if rec.payment_move_id.state != 'posted':
                raise UserError(_(
                    'Payment entry %(entry)s must be posted before confirming payment.',
                    entry=rec.payment_move_id.name,
                ))
            rec.state = 'paid'
            rec.message_post(body=_('Custody payment confirmed. Journal entry has been posted.'))
        return True

    def action_submit_settlement(self):
        """Submit settlement lines for accountant review."""
        for rec in self:
            if rec.state not in ('paid', 'partially_settled', 'overdue'):
                raise UserError(_('Custody must be paid before settlement.'))
            if not rec.line_ids:
                raise UserError(_('Add at least one settlement line.'))
            submitted_count = 0
            for line in rec.line_ids:
                if line.state == 'draft':
                    line.state = 'submitted'
                    submitted_count += 1
            # Labor/equipment integrations create their settlement lines in
            # submitted state already. Treat those as a valid submission.
            if not submitted_count and not rec.line_ids.filtered(
                lambda line: line.state == 'submitted'
            ):
                raise UserError(_('No draft settlement lines to submit.'))
        return True

    def action_approve_settlement(self):
        """Accountant approves settlement lines and creates a single consolidated accounting entry."""
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can approve custody settlements.'))
        for rec in self:
            if rec.state not in ('paid', 'partially_settled', 'overdue'):
                raise UserError(_('Custody must be paid before approving settlement.'))
            submitted_lines = rec.line_ids.filtered(lambda l: l.state == 'submitted')
            if not submitted_lines:
                raise UserError(_('No submitted settlement lines to approve.'))
            missing_attachments = submitted_lines.filtered(
                lambda line: line.attachment_required and not line.attachment_ids
            )
            if missing_attachments:
                raise UserError(_(
                    'Attachments are required for settlement lines: %s',
                    ', '.join(missing_attachments.mapped('description')),
                ))
            for line in submitted_lines:
                self.env['construction.required.document.rule'].check_required_documents(
                    line, attachments=line.attachment_ids, amount=line.amount,
                )
            submitted_total = sum(submitted_lines.mapped('amount'))
            if rec.currency_id.compare_amounts(submitted_total, rec.remaining_amount) > 0:
                raise ValidationError(_(
                    'Submitted settlement amount (%(submitted)s) exceeds the remaining custody balance (%(remaining)s).',
                    submitted=submitted_total, remaining=rec.remaining_amount,
                ))

            journal = self.env['account.journal'].search([
                ('type', '=', 'general'),
                ('company_id', '=', rec.company_id.id),
            ], limit=1)
            if not journal:
                raise UserError(_(
                    'No general/miscellaneous journal found for company %(company)s.',
                    company=rec.company_id.display_name,
                ))

            advance_account = rec.company_id.custody_advance_account_id
            if not advance_account:
                raise UserError(_('No custody advance account configured.'))

            move_lines = []
            total_amount = 0.0
            earliest_date = fields.Date.context_today(self)

            for line in submitted_lines:
                line.state = 'approved'
                if line.amount <= 0:
                    continue
                if line.date and line.date < earliest_date:
                    earliest_date = line.date
                
                # Resolve account
                account_id = line.account_id.id
                if not account_id:
                    raise UserError(_(
                        'Select an expense account for settlement line "%(line)s".',
                        line=line.description,
                    ))
                
                # Add debit line (Expenses - partner_id should be False, not the custodian engineer!)
                move_lines.append((0, 0, {
                    'name': _('Settlement: %s - %s', rec.name, line.description),
                    'debit': line.amount,
                    'credit': 0.0,
                    'account_id': account_id,
                    'partner_id': False,
                    'analytic_distribution': (
                        {str(rec.analytic_account_id.id): 100}
                        if rec.analytic_account_id else {}
                    ),
                    'boq_line_id': line.boq_line_id.id if line.boq_line_id else False,
                    'cost_code_id': line.cost_code_id.id if line.cost_code_id else False,
                    'project_id': rec.project_id.id,
                }))
                total_amount += line.amount

            if total_amount > 0:
                # Add credit line to offset advance (Here partner_id MUST be the custodian engineer!)
                move_lines.append((0, 0, {
                    'name': _('Settlement Offset: %s', rec.name),
                    'debit': 0.0,
                    'credit': total_amount,
                    'account_id': advance_account.id,
                    'partner_id': rec.partner_id.id,
                }))

                move = self.env['account.move'].create({
                    'journal_id': journal.id,
                    'date': earliest_date,
                    'ref': rec.name,
                    'partner_id': rec.partner_id.id,
                    'line_ids': move_lines,
                    'company_id': rec.company_id.id,
                })
                # Automatically post the settlement entry
                move.action_post()
                submitted_lines.write({'settlement_move_id': move.id})
                self.env['construction.labor'].search([
                    ('settlement_line_id', 'in', submitted_lines.ids),
                    ('state', '=', 'settlement_submitted'),
                ]).write({'state': 'settled'})
                self.env['construction.equipment'].search([
                    ('settlement_line_id', 'in', submitted_lines.ids),
                    ('state', '=', 'settlement_submitted'),
                ]).write({'state': 'settled'})
                
                rec.message_post(
                    body=_('Consolidated journal entry %s posted for settlement of amount %s',
                           move.name, total_amount)
                )

            if rec.currency_id.is_zero(rec.remaining_amount):
                rec.state = 'settled'
            else:
                rec.state = 'partially_settled'
        return True

    def action_reject(self):
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted custodies can be rejected.'))
            rec.state = 'rejected'

    def action_cancel(self):
        for rec in self:
            if rec.payment_move_id or rec.line_ids.filtered('settlement_move_id'):
                raise UserError(_(
                    'A custody with posted payment or settlement entries cannot be '
                    'cancelled. Reverse the accounting documents through the standard '
                    'accounting flow first.'
                ))
            if rec.state in ('paid', 'partially_settled', 'settled', 'overdue'):
                raise UserError(_('Paid or settled custodies cannot be cancelled.'))
            rec.state = 'cancelled'

    def cron_check_overdue(self):
        """Check for overdue custodies (called by cron)."""
        today = fields.Date.context_today(self)
        overdue = self.search([
            ('state', 'in', ['paid', 'partially_settled']),
            ('date_due', '<', today),
        ])
        overdue.write({'state': 'overdue'})

    @api.constrains('requested_amount', 'approved_amount')
    def _check_amounts(self):
        for rec in self:
            if rec.requested_amount <= 0:
                raise ValidationError(_('Requested amount must be positive.'))
            if rec.approved_amount and rec.approved_amount < 0:
                raise ValidationError(_('Approved amount cannot be negative.'))
            if rec.approved_amount and rec.approved_amount > rec.requested_amount:
                raise ValidationError(_('Approved amount (%(approved)s) cannot exceed requested amount (%(requested)s).',
                    approved=rec.approved_amount, requested=rec.requested_amount))


class ConstructionSiteCustodySettlementLine(models.Model):
    _name = 'construction.site.custody.settlement.line'
    _description = 'Custody Settlement Line'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'date, id'

    custody_id = fields.Many2one(
        'construction.site.custody', string='Custody',
        required=True, ondelete='cascade',
    )
    date = fields.Date(
        string='Date', required=True,
        default=fields.Date.context_today, tracking=True,
    )
    description = fields.Char(
        string='Description', required=True,
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict', tracking=True,
    )
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        ondelete='restrict', tracking=True,
    )
    account_id = fields.Many2one(
        'account.account', string='Expense Account',
        domain="[('company_ids', 'in', company_id)]",
        ondelete='restrict', tracking=True,
    )
    product_id = fields.Many2one(
        'product.product', string='Product',
        ondelete='restrict',
    )
    amount = fields.Monetary(
        string='Amount', required=True,
        currency_field='currency_id',
        )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='custody_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='custody_id.company_id', store=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='custody_id.project_id', store=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='custody_id.analytic_account_id', store=True,
    )
    attachment_required = fields.Boolean(
        string='Attachment Required',
    )
    attachment_ids = fields.Many2many(
        'ir.attachment', string='Attachments',
    )
    settlement_move_id = fields.Many2one(
        'account.move', string='Settlement Journal Entry',
        readonly=True, copy=False, ondelete='restrict',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='State', default='draft', required=True,
    )

    @api.constrains('amount')
    def _check_amount(self):
        for line in self:
            if line.amount <= 0:
                raise ValidationError(_('Settlement amount must be positive.'))

    @api.constrains(
        'custody_id', 'boq_line_id', 'cost_code_id', 'account_id', 'company_id',
    )
    def _check_scope(self):
        for line in self:
            if line.boq_line_id and line.boq_line_id.project_id != line.project_id:
                raise ValidationError(_('The BOQ line must belong to the custody project.'))
            if line.cost_code_id and line.cost_code_id.company_id != line.company_id:
                raise ValidationError(_('The cost code must belong to the custody company.'))
            if line.account_id and line.company_id not in line.account_id.company_ids:
                raise ValidationError(_('The expense account must belong to the custody company.'))

    def write(self, vals):
        workflow_fields = {'state', 'settlement_move_id'}
        if set(vals) - workflow_fields and any(line.state != 'draft' for line in self):
            raise UserError(_('Submitted settlement lines cannot be financially modified.'))
        if (
            workflow_fields.intersection(vals)
            and vals.get('state') == 'approved'
            and not self.env.is_superuser()
            and not self.env.user.has_group('base.group_system')
            and not self.env.user.has_group(
                'ff_construction_ultimate.group_construction_accountant'
            )
        ):
            raise AccessError(_('Only a Construction Accountant can approve settlement lines.'))
        return super().write(vals)

    def unlink(self):
        if any(line.state != 'draft' for line in self):
            raise UserError(_('Only draft settlement lines can be deleted.'))
        return super().unlink()

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        if self.boq_line_id:
            if self.boq_line_id.cost_code_id:
                self.cost_code_id = self.boq_line_id.cost_code_id
                if self.boq_line_id.cost_code_id.default_account_id:
                    self.account_id = self.boq_line_id.cost_code_id.default_account_id
            if not self.product_id and self.boq_line_id.product_id:
                self.product_id = self.boq_line_id.product_id
            if not self.description:
                self.description = self.boq_line_id.name

    @api.onchange('cost_code_id')
    def _onchange_cost_code_id(self):
        """Auto-fill expense account from cost code's default account."""
        if self.cost_code_id and self.cost_code_id.default_account_id:
            self.account_id = self.cost_code_id.default_account_id
