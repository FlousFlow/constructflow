# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionSubcontract(models.Model):
    _name = 'construction.subcontract'
    _description = 'Subcontract Agreement'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'approved': 'ff_construction_ultimate.group_construction_project_manager',
        'active': 'ff_construction_ultimate.group_construction_project_manager',
        'suspended': 'ff_construction_ultimate.group_construction_project_manager',
        'closed': 'ff_construction_ultimate.group_construction_project_manager',
    }
    _check_company_auto = True
    _order = 'contract_date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='restrict', required=True, check_company=True,
    )
    subcontractor_id = fields.Many2one(
        'res.partner', string='Subcontractor',
        required=True,
        ondelete='restrict',
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='project_id.analytic_account_id', store=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='company_id.currency_id',
    )
    contract_date = fields.Date(
        string='Contract Date', required=True,
        default=fields.Date.context_today,
    )
    start_date = fields.Date(
        string='Start Date',
    )
    end_date = fields.Date(
        string='End Date',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('approved', 'Approved'),
            ('active', 'Active'),
            ('suspended', 'Suspended'),
            ('closed', 'Closed'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True,
    )
    line_ids = fields.One2many(
        'construction.subcontract.line', 'subcontract_id',
        string='Contract Lines',
        copy=True,
    )
    contract_amount = fields.Monetary(
        string='Contract Amount',
        compute='_compute_contract_amount', store=True,
        currency_field='currency_id',
        tracking=True,
    )
    base_contract_amount = fields.Monetary(
        string='Base Contract Amount',
        compute='_compute_contract_amount', store=True,
        currency_field='currency_id',
    )
    variation_amount = fields.Monetary(
        string='Applied Variations',
        compute='_compute_contract_amount', store=True,
        currency_field='currency_id',
    )
    advance_payment_amount = fields.Monetary(
        string='Advance Payment Amount',
        currency_field='currency_id',
            tracking=True,
        )
    advance_payment_rate = fields.Float(
        string='Advance Payment Rate (%)',
    )
    advance_payment_journal_id = fields.Many2one(
        'account.journal', string='Advance Payment Journal',
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help='Journal used to pay the subcontractor advance.',
    )
    advance_payment_id = fields.Many2one(
        'account.payment', string='Advance Payment',
        readonly=True, copy=False,
        help='Outbound payment that actually paid the subcontractor advance.',
    )
    advance_paid_amount = fields.Monetary(
        string='Advance Paid',
        currency_field='currency_id', readonly=True, copy=False,
        help='Amount actually paid to the subcontractor as advance.',
    )
    retention_rate = fields.Float(
        string='Retention Rate (%)',
    )
    retention_cap_amount = fields.Monetary(
        string='Retention Cap',
        currency_field='currency_id',
        help='Maximum total retention that can be deducted.',
    )
    withholding_tax_percent = fields.Float(
        string='Withholding Tax Rate (%)',
        help='Egyptian withholding tax (خصم من المنبع) deducted from each '
             'certificate payment and remitted to the Tax Authority.',
    )
    wht_total_amount = fields.Monetary(
        string='Total Withholding Tax',
        currency_field='currency_id',
        compute='_compute_financials', store=True,
        help='Total withholding tax deducted across all paid certificates.',
    )
    certified_amount = fields.Monetary(
        string='Certified Amount',
        currency_field='currency_id',
        compute='_compute_financials', store=True,
    )
    billed_amount = fields.Monetary(
        string='Billed Amount',
        currency_field='currency_id',
        compute='_compute_financials', store=True,
    )
    paid_amount = fields.Monetary(
        string='Paid Amount',
        currency_field='currency_id',
        compute='_compute_financials', store=True,
    )
    remaining_contract_amount = fields.Monetary(
        string='Remaining Contract',
        currency_field='currency_id',
        compute='_compute_financials', store=True,
    )
    certificate_ids = fields.One2many(
        'construction.subcontract.certificate', 'subcontract_id',
        string='Certificates',
    )
    certificate_count = fields.Integer(
        string='Certificate Count', compute='_compute_certificate_count',
    )
    vo_ids = fields.One2many(
        'construction.variation.order', 'subcontract_id',
        string='Variation Orders',
    )
    vo_count = fields.Integer(
        string='VO Count', compute='_compute_vo_count',
    )
    notes = fields.Text(
        string='Notes',
    )

    @api.depends('line_ids.subtotal', 'vo_ids.state', 'vo_ids.vo_type', 'vo_ids.amount')
    def _compute_contract_amount(self):
        for rec in self:
            rec.base_contract_amount = sum(rec.line_ids.mapped('subtotal'))
            additions = sum(rec.vo_ids.filtered(
                lambda vo: vo.state == 'applied' and vo.vo_type == 'addition'
            ).mapped('amount'))
            deductions = sum(rec.vo_ids.filtered(
                lambda vo: vo.state == 'applied' and vo.vo_type == 'deduction'
            ).mapped('amount'))
            rec.variation_amount = additions - deductions
            rec.contract_amount = rec.base_contract_amount + rec.variation_amount

    @api.constrains('project_id', 'company_id')
    def _check_project_company_scope(self):
        for rec in self:
            if rec.project_id and rec.project_id.company_id != rec.company_id:
                raise ValidationError(_('The subcontract project must belong to the subcontract company.'))

    @api.depends('certificate_ids.state', 'certificate_ids.net_amount',
                 'certificate_ids.vendor_bill_id')
    def _compute_financials(self):
        for rec in self:
            approved_certs = rec.certificate_ids.filtered(
                lambda c: c.state in ('approved', 'billed', 'paid')
            )
            rec.certified_amount = sum(
                approved_certs.mapped('gross_amount')
            )
            billed_certs = rec.certificate_ids.filtered(
                lambda c: c.state in ('billed', 'paid')
            )
            rec.billed_amount = sum(
                billed_certs.mapped('net_amount')
            )
            paid_certs = rec.certificate_ids.filtered(
                lambda c: c.state == 'paid'
            )
            rec.paid_amount = sum(
                paid_certs.mapped('net_amount')
            )
            rec.wht_total_amount = sum(
                paid_certs.mapped('withholding_tax_amount')
            )
            rec.remaining_contract_amount = (
                rec.contract_amount - rec.certified_amount
            )

    @api.depends('certificate_ids')  # non-stored, but declared so ORM invalidates correctly
    def _compute_certificate_count(self):
        for rec in self:
            rec.certificate_count = len(rec.certificate_ids)

    @api.depends('vo_ids')
    def _compute_vo_count(self):
        for rec in self:
            rec.vo_count = len(rec.vo_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.subcontract'
                ) or _('New')
        return super().create(vals_list)

    # --- Actions ---
    def action_approve(self):
        if not (
            self.env.user.has_group(
                'ff_construction_ultimate.group_construction_project_manager'
            )
            or self.env.user.has_group('base.group_system')
        ):
            raise AccessError(_(
                'Only a Construction Project Manager can approve subcontracts.'
            ))
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft subcontracts can be approved.'))
            if not rec.subcontractor_id:
                raise UserError(_('Please select a subcontractor before approving.'))
            if not rec.project_id:
                raise UserError(_('Please select a project before approving.'))
            if not rec.line_ids:
                raise UserError(_('Add at least one contract line.'))
            attachments = self.env['ir.attachment'].search([
                ('res_model', '=', rec._name), ('res_id', '=', rec.id),
            ])
            self.env['construction.required.document.rule'].check_required_documents(
                rec, attachments=attachments, amount=rec.contract_amount,
            )
            rec.state = 'approved'
        return True

    def action_activate(self):
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Only approved subcontracts can be activated.'))
            if not rec.start_date:
                raise UserError(_('Please set a start date before activating.'))
            rec.state = 'active'
        return True

    def action_suspend(self):
        for rec in self:
            if rec.state != 'active':
                raise UserError(_('Only active subcontracts can be suspended.'))
            rec.state = 'suspended'
        return True

    def action_resume(self):
        for rec in self:
            if rec.state != 'suspended':
                raise UserError(_('Only suspended subcontracts can be resumed.'))
            rec.state = 'active'
        return True

    def action_close(self):
        for rec in self:
            if rec.state not in ('active', 'suspended'):
                raise UserError(_('Only active or suspended subcontracts can be closed.'))
            rec.state = 'closed'
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ('closed',):
                raise UserError(_('Closed subcontracts cannot be cancelled.'))
            rec.state = 'cancelled'
        return True
    def action_view_certificates(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Certificates'),
            'res_model': 'construction.subcontract.certificate',
            'view_mode': 'list,form',
            'domain': [('subcontract_id', '=', self.id)],
            'context': {'default_subcontract_id': self.id},
        }

    def action_pay_advance(self):
        """Pay the subcontractor advance (outbound payment).

        The advance asset account is DEBITED here (real cash out), so the
        advance deductions on later certificates (which CREDIT the same asset)
        now reconcile instead of building an unexplained credit balance.
        """
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can pay subcontractor advances.'))
        for rec in self:
            if rec.state != 'active':
                raise UserError(_('Only active subcontracts can have their advance paid.'))
            if rec.advance_payment_id:
                raise UserError(_('The subcontractor advance is already paid.'))
            if not rec.advance_payment_amount:
                raise UserError(_('This subcontract has no advance payment amount set.'))
            if not rec.subcontractor_id:
                raise UserError(_('Please select a subcontractor before paying the advance.'))
            if not rec.advance_payment_journal_id:
                raise UserError(_('Please select a Payment Journal for the advance.'))
            advance_account = rec.company_id.construction_subcontract_advance_account_id
            if not advance_account:
                raise UserError(_(
                    'Configure the Subcontract Advance Asset Account before '
                    'paying the advance.'
                ))

            payment = self.env['account.payment'].create({
                'payment_type': 'outbound',
                'partner_type': 'supplier',
                'partner_id': rec.subcontractor_id.id,
                'amount': rec.advance_payment_amount,
                'date': fields.Date.context_today(rec),
                'journal_id': rec.advance_payment_journal_id.id,
                'destination_account_id': advance_account.id,
                'memo': _('Advance Payment to %(sub)s for Subcontract %(ref)s',
                         sub=rec.subcontractor_id.name, ref=rec.name),
            })
            payment.action_post()
            rec.write({
                'advance_payment_id': payment.id,
                'advance_paid_amount': rec.advance_payment_amount,
            })
            rec.message_post(body=_(
                '💵 Advance of %(amount)s paid to %(sub)s — linked payment %(pay)s.',
                amount=rec.advance_paid_amount,
                sub=rec.subcontractor_id.name,
                pay=payment.name,
            ))
        return True

    def action_view_advance_payment(self):
        self.ensure_one()
        if not self.advance_payment_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': _('Advance Payment'),
            'res_model': 'account.payment',
            'res_id': self.advance_payment_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for rec in self:
            if rec.start_date and rec.end_date and rec.start_date > rec.end_date:
                raise ValidationError(_('Start date must be before end date.'))

    @api.constrains('advance_payment_rate', 'retention_rate', 'withholding_tax_percent')
    def _check_rates(self):
        for rec in self:
            if rec.advance_payment_rate and (rec.advance_payment_rate < 0 or rec.advance_payment_rate > 100):
                raise ValidationError(_('Advance payment rate must be between 0 and 100.'))
            if rec.retention_rate and (rec.retention_rate < 0 or rec.retention_rate > 100):
                raise ValidationError(_('Retention rate must be between 0 and 100.'))
            if rec.withholding_tax_percent and (rec.withholding_tax_percent < 0 or rec.withholding_tax_percent > 100):
                raise ValidationError(_('Withholding tax rate must be between 0 and 100.'))

    @api.constrains('advance_payment_amount', 'contract_amount')
    def _check_advance_amount(self):
        for rec in self:
            if rec.advance_payment_amount and rec.advance_payment_amount < 0:
                raise ValidationError(_('Advance payment amount cannot be negative.'))
            if rec.advance_payment_amount and rec.contract_amount and rec.advance_payment_amount > rec.contract_amount:
                raise ValidationError(_('Advance payment amount cannot exceed the contract amount.'))


class ConstructionSubcontractLine(models.Model):
    _name = 'construction.subcontract.line'
    _description = 'Subcontract Line'
    _order = 'sequence, id'

    subcontract_id = fields.Many2one(
        'construction.subcontract', string='Subcontract',
        required=True, ondelete='cascade',
    )
    sequence = fields.Integer(
        default=10,
    )
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        ondelete='restrict', check_company=True,
        domain="[('project_id', '=', project_id)]",
    )
    product_id = fields.Many2one(
        'product.product', string='Product',
        related='boq_line_id.product_id', store=True,
        help='Product linked to the BOQ line. Used for vendor bill creation.',
    )
    billing_route = fields.Selection(
        related='boq_line_id.billing_route', store=True,
        string='Billing Route', readonly=True,
        help='Inherited from the BOQ item. Lines without a BOQ item are treated '
             'as direct services for backward compatibility.',
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict', check_company=True,
    )
    description = fields.Char(
        string='Description', required=True,
    )
    uom_id = fields.Many2one(
        'uom.uom', string='UoM',
        ondelete='restrict',
    )
    quantity = fields.Float(
        string='Contract Quantity',
        digits='Product Unit of Measure',
    )
    unit_price = fields.Monetary(
        string='Unit Price',
        currency_field='currency_id',
    )
    subtotal = fields.Monetary(
        string='Subtotal',
        currency_field='currency_id',
        compute='_compute_subtotal', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='subcontract_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='subcontract_id.company_id', store=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='subcontract_id.project_id', store=True,
    )
    quantity_certified = fields.Float(
        string='Quantity Certified',
        digits='Product Unit of Measure',
        compute='_compute_certified', store=True,
    )
    amount_certified = fields.Monetary(
        string='Amount Certified',
        currency_field='currency_id',
        compute='_compute_certified', store=True,
    )
    remaining_quantity = fields.Float(
        string='Remaining Quantity',
        digits='Product Unit of Measure',
        compute='_compute_certified', store=True,
    )
    notes = fields.Text(
        string='Notes',
    )

    certificate_line_ids = fields.One2many(
        'construction.subcontract.certificate.line', 'subcontract_line_id',
        string='Certificate Lines',
    )

    @api.depends('quantity', 'unit_price')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.unit_price

    @api.constrains('boq_line_id', 'project_id', 'cost_code_id', 'company_id')
    def _check_line_scope(self):
        for line in self:
            if line.boq_line_id and line.boq_line_id.project_id != line.project_id:
                raise ValidationError(_('The BOQ line must belong to the subcontract project.'))
            if line.cost_code_id and line.cost_code_id.company_id != line.company_id:
                raise ValidationError(_('The cost code must belong to the subcontract company.'))

    @api.depends('quantity', 'certificate_line_ids.cumulative_qty',
                 'certificate_line_ids.cumulative_amount',
                 'certificate_line_ids.certificate_id.state')
    def _compute_certified(self):
        for line in self:
            line.quantity_certified = 0.0
            line.amount_certified = 0.0
            line.remaining_quantity = line.quantity

        if not self.ids:
            return

        self.env.cr.execute("""
            SELECT scc.subcontract_line_id,
                   COALESCE(SUM(scc.current_qty), 0) AS qty,
                   COALESCE(SUM(scc.current_amount), 0) AS amount
            FROM construction_subcontract_certificate_line scc
            JOIN construction_subcontract_certificate sc
                ON sc.id = scc.certificate_id
            WHERE scc.subcontract_line_id IN %s
              AND sc.state IN ('approved', 'billed', 'paid')
            GROUP BY scc.subcontract_line_id
        """, (tuple(self.ids),))
        for row in self.env.cr.dictfetchall():
            line = self.browse(row['subcontract_line_id'])
            line.quantity_certified = row['qty']
            line.amount_certified = row['amount']
            line.remaining_quantity = line.quantity - row['qty']

    @api.constrains('quantity', 'unit_price')
    def _check_positive(self):
        for line in self:
            if line.quantity < 0:
                raise ValidationError(_('Quantity cannot be negative.'))
            if line.unit_price < 0:
                raise ValidationError(_('Unit price cannot be negative.'))

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        if self.boq_line_id:
            if self.boq_line_id.cost_code_id:
                self.cost_code_id = self.boq_line_id.cost_code_id
            if not self.description:
                self.description = self.boq_line_id.name
            if not self.uom_id:
                self.uom_id = self.boq_line_id.uom_id
            if not self.unit_price:
                self.unit_price = self.boq_line_id.unit_estimated_cost
            if not self.quantity:
                self.quantity = self.boq_line_id.quantity_contract
