# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import Command, api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class ConstructionSubcontractCertificate(models.Model):
    _name = 'construction.subcontract.certificate'
    _description = 'Subcontract Progress Certificate'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'engineer_approved': 'ff_construction_ultimate.group_construction_site_engineer',
        'accountant_review': 'ff_construction_ultimate.group_construction_accountant',
        'approved': 'ff_construction_ultimate.group_construction_project_manager',
        'billed': 'ff_construction_ultimate.group_construction_accountant',
        'paid': 'ff_construction_ultimate.group_construction_accountant',
        'rejected': 'ff_construction_ultimate.group_construction_project_manager',
        'cancelled': 'ff_construction_ultimate.group_construction_project_manager',
    }
    _check_company_auto = True
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    subcontract_id = fields.Many2one(
        'construction.subcontract', string='Subcontract',
        required=True, ondelete='restrict', index=True, check_company=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='subcontract_id.project_id', store=True, index=True,
    )
    subcontractor_id = fields.Many2one(
        'res.partner', string='Subcontractor',
        related='subcontract_id.subcontractor_id', store=True,
    )
    date = fields.Date(
        string='Certificate Date', required=True,
        default=fields.Date.context_today,
    )
    period_from = fields.Date(
        string='Period From',
    )
    period_to = fields.Date(
        string='Period To',
    )
    line_ids = fields.One2many(
        'construction.subcontract.certificate.line', 'certificate_id',
        string='Certificate Lines',
    )
    gross_amount = fields.Monetary(
        string='Gross Amount',
        currency_field='currency_id',
        compute='_compute_amounts', store=True, tracking=True, recursive=True,
    )
    retention_amount = fields.Monetary(
        string='Retention',
        currency_field='currency_id',
        compute='_compute_amounts', store=True, tracking=True, recursive=True,
    )
    advance_deduction_amount = fields.Monetary(
        string='Advance Deduction',
        currency_field='currency_id',
        compute='_compute_amounts', store=True, tracking=True, recursive=True,
    )
    penalty_amount = fields.Monetary(
        string='Penalty',
        currency_field='currency_id', tracking=True,
    )
    tax_amount = fields.Monetary(
        string='Tax',
        currency_field='currency_id', tracking=True,
    )
    withholding_tax_amount = fields.Monetary(
        string='Withholding Tax (خصم من المنبع)',
        currency_field='currency_id',
        compute='_compute_amounts', store=True, tracking=True, recursive=True,
        help='Egyptian withholding tax deducted from this certificate at the '
             'subcontract withholding tax rate.',
    )
    net_amount = fields.Monetary(
        string='Net Amount',
        currency_field='currency_id',
        compute='_compute_amounts', store=True, tracking=True, recursive=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='subcontract_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='subcontract_id.company_id', store=True,
    )
    vendor_bill_id = fields.Many2one(
        'account.move', string='Vendor Bill',
        readonly=True,
    )
    purchase_order_id = fields.Many2one(
        'purchase.order', string='Purchase Order',
        readonly=True,
        help='Purchase Order created for stockable items from this certificate.',
    )
    has_purchase_lines = fields.Boolean(
        compute='_compute_route_flags',
        help='Technical flag: the certificate contains Purchase / Stock lines.',
    )
    has_service_lines = fields.Boolean(
        compute='_compute_route_flags',
        help='Technical flag: the certificate contains direct service lines.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('engineer_approved', 'Engineer Approved'),
            ('accountant_review', 'Accountant Review'),
            ('approved', 'Approved'),
            ('billed', 'Billed'),
            ('paid', 'Paid'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True, index=True,
    )
    notes = fields.Text(
        string='Notes',
    )
    budget_override = fields.Boolean(
        string='Budget Override',
        help='Check to bypass budget block (requires Manager or CFO permission).',
    )

    @api.depends('line_ids.billing_route')
    def _compute_route_flags(self):
        for rec in self:
            rec.has_purchase_lines = any(
                line.billing_route == 'purchase_stock' for line in rec.line_ids
            )
            rec.has_service_lines = any(
                line.billing_route != 'purchase_stock' for line in rec.line_ids
            )

    @api.model_create_multi
    def create(self, vals_list):
        target_states = []
        for vals in vals_list:
            target_states.append(vals.pop('state', 'draft'))
            vals['state'] = 'draft'
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.subcontract.certificate'
                ) or _('New')
        records = super().create(vals_list)
        for record, target_state in zip(records, target_states):
            if target_state != 'draft':
                record.write({'state': target_state})
        return records

    @api.onchange('subcontract_id')
    def _onchange_subcontract_id(self):
        if not self.subcontract_id:
            self.line_ids = [(5, 0, 0)]
            return

        # Find latest approved certificate for this subcontract
        prev_cert = self.env['construction.subcontract.certificate'].search([
            ('subcontract_id', '=', self.subcontract_id.id),
            ('state', 'in', ('approved', 'billed', 'paid'))
        ], order='date desc, id desc', limit=1)

        lines = []
        for line in self.subcontract_id.line_ids:
            previous_qty = 0.0
            if prev_cert:
                prev_line = prev_cert.line_ids.filtered(
                    lambda l: l.subcontract_line_id.id == line.id
                )
                if prev_line:
                    previous_qty = prev_line[:1].cumulative_qty

            lines.append((0, 0, {
                'subcontract_line_id': line.id,
                'previous_qty': previous_qty,
                'current_qty': 0.0,
            }))
        self.line_ids = [(5, 0, 0)] + lines

    @api.depends('line_ids.current_amount', 'penalty_amount', 'tax_amount',
                 'subcontract_id.retention_rate',
                 'subcontract_id.retention_cap_amount',
                 'subcontract_id.advance_payment_amount',
                 'subcontract_id.advance_payment_rate',
                 'subcontract_id.withholding_tax_percent',
                 'subcontract_id.certificate_ids.state',
                 'subcontract_id.certificate_ids.retention_amount',
                 'subcontract_id.certificate_ids.advance_deduction_amount')
    def _compute_amounts(self):
        for rec in self:
            rec.gross_amount = sum(rec.line_ids.mapped('current_amount'))
            # Retention = gross * retention_rate
            retention_rate = rec.subcontract_id.retention_rate or 0
            rec.retention_amount = rec.gross_amount * retention_rate / 100
            # Check retention cap
            if rec.subcontract_id.retention_cap_amount:
                total_retention = sum(
                    rec.subcontract_id.certificate_ids.filtered(
                        lambda c: c.state in ('approved', 'billed', 'paid')
                        and c.id != rec.id
                    ).mapped('retention_amount')
                ) + rec.retention_amount
                if total_retention > rec.subcontract_id.retention_cap_amount:
                    rec.retention_amount = max(
                        0, rec.subcontract_id.retention_cap_amount
                        - (total_retention - rec.retention_amount)
                    )
            # Advance deduction
            rec.advance_deduction_amount = 0.0
            advance_remaining = (
                rec.subcontract_id.advance_payment_amount
                - sum(rec.subcontract_id.certificate_ids.filtered(
                    lambda c: c.state in ('approved', 'billed', 'paid')
                    and c.id != rec.id
                ).mapped('advance_deduction_amount'))
            )
            if advance_remaining > 0:
                rec.advance_deduction_amount = min(
                    rec.gross_amount * (
                        rec.subcontract_id.advance_payment_rate or 0
                    ) / 100,
                    advance_remaining,
                )
            # Withholding tax (Egyptian خصم من المنبع) — on gross, not on net
            wht_rate = rec.subcontract_id.withholding_tax_percent or 0
            rec.withholding_tax_amount = rec.gross_amount * wht_rate / 100
            # Net
            rec.net_amount = (
                rec.gross_amount
                - rec.retention_amount
                - rec.advance_deduction_amount
                - rec.penalty_amount
                - rec.withholding_tax_amount
                + rec.tax_amount
            )

    # --- Actions ---
    def _notify_group(self, group_xmlid, message):
        """Post a notification message to the chatter — followers get notified."""
        self.message_post(
            body=message,
            message_type='notification',
            subtype_xmlid='mail.mt_comment',
        )

    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft certificates can be submitted.'))
            if not rec.subcontract_id:
                raise UserError(_('Please select a subcontract before submitting.'))
            if not rec.line_ids:
                raise UserError(_('Add at least one certificate line.'))
            rec.state = 'submitted'
            rec._notify_group(
                'ff_construction_ultimate.group_construction_site_engineer',
                _('📋 Certificate %(cert)s (%(amount)s) submitted for engineer approval — %(project)s.',
                  cert=rec.name, amount=rec.gross_amount, project=rec.project_id.name),
            )
        return True

    def action_engineer_approve(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_site_engineer')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Site Engineer can perform technical approval.'))
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted certificates can be engineer approved.'))
            for line in rec.line_ids:
                if line.subcontract_line_id:
                    remaining = line.subcontract_line_id.remaining_quantity
                    if line.current_qty > remaining:
                        raise UserError(
                            _('Line %(desc)s: Current quantity (%(cur)s) '
                              'exceeds remaining contract quantity (%(rem)s).',
                              desc=line.description,
                              cur=line.current_qty, rem=remaining)
                        )
            rec.state = 'engineer_approved'
            rec._notify_group(
                'ff_construction_ultimate.group_construction_accountant',
                _('✅ Certificate %(cert)s engineer-approved — ready for accounting review.',
                  cert=rec.name),
            )
        return True

    def action_accountant_review(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can review subcontract certificates.'))
        for rec in self:
            if rec.state != 'engineer_approved':
                raise UserError(_('Certificate must be engineer approved first.'))
            rec.state = 'accountant_review'
        return True

    def action_approve(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_project_manager')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Project Manager can approve subcontract certificates.'))
        for rec in self:
            if rec.state != 'accountant_review':
                raise UserError(_('Certificate must be reviewed by accountant first.'))
            rule_attachments = self.env['ir.attachment'].search([
                ('res_model', '=', rec._name), ('res_id', '=', rec.id),
            ])
            self.env['construction.required.document.rule'].check_required_documents(
                rec, attachments=rule_attachments, amount=rec.net_amount,
            )

            # --- 1.2 Contract Limit Alert ---
            sub = rec.subcontract_id
            total_certified = sum(
                sub.certificate_ids.filtered(
                    lambda c: c.state in ('approved', 'billed', 'paid')
                ).mapped('gross_amount')
            ) + rec.gross_amount
            if total_certified > sub.contract_amount:
                raise UserError(_(
                    '⚠️ Contract Limit Exceeded!\n'
                    'Total certified (incl. this certificate): %(total)s\n'
                    'Contract amount: %(contract)s\n'
                    'Please create a Variation Order or adjust certificate amounts.',
                    total=total_certified,
                    contract=sub.contract_amount,
                ))

            # --- 1.3 BOQ Budget Check ---
            budget_blocked = []
            budget_warnings = []
            for line in rec.line_ids:
                boq_line = line.subcontract_line_id.boq_line_id
                if boq_line and boq_line.project_id:
                    allowed, status, msg = boq_line.check_budget(
                        line.current_amount
                    )
                    if not allowed:
                        budget_blocked.append(
                            f'{boq_line.name}: {msg}'
                        )
                    elif status in ('warning', 'over_budget', 'manager_approval'):
                        budget_warnings.append(
                            f'{boq_line.name}: {msg}'
                        )
            if budget_blocked:
                if rec.budget_override and self.env.user.has_group(
                        'ff_construction_ultimate.group_construction_manager'):
                    rec.message_post(
                        body=_(
                            '⚠️ Budget exceeded (overridden by manager):\n%(lines)s',
                            lines='\n'.join(budget_blocked),
                        ))
                else:
                    raise UserError(
                        _('🛑 Budget exceeded:\n%(lines)s\n\n'
                          'To allow override: enable "Budget Override" (requires manager access).',
                          lines='\n'.join(budget_blocked),
                        ))
            if budget_warnings:
                rec.message_post(
                    body=_('⚠️ Budget warnings:\n') + '\n'.join(budget_warnings)
                )
            rec.budget_override = False

            # --- 1.4 Require attachments ---
            if not rec.message_attachment_count:
                raise UserError(_(
                    'Please attach supporting documents before approving.\n'
                    'At minimum: progress photos, technical report, or signed delivery note.'
                ))

            rec.state = 'approved'
        return True

    def action_create_purchase_order(self):
        """Create a draft PO only for BOQ lines routed through purchasing.

        Does NOT auto-confirm or auto-receive. The user must complete the
        standard Odoo procurement flow manually:
        1. Confirm PO → generates incoming picking
        2. Choose warehouse (site or company)
        3. Receive stock (validate picking)
        4. Create vendor bill (when ready)

        Direct-service lines stay on the certificate and are included later in
        the single routed vendor bill.
        """
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_('Certificate must be approved before creating Purchase Order.'))
        if self.purchase_order_id:
            raise UserError(_('Purchase Order %s already exists.', self.purchase_order_id.name))

        purchase_lines = self.line_ids.filtered(
            lambda line: line.billing_route == 'purchase_stock'
        )
        if not purchase_lines:
            raise UserError(_(
                'This certificate has no BOQ lines routed to Purchase / Stock.\n'
                'Create the vendor bill directly for service lines.'
            ))

        invalid_lines = purchase_lines.filtered(
            lambda line: not line.product_id or not line.product_id.is_storable
        )
        if invalid_lines:
            raise UserError(_(
                'Purchase / Stock lines must use inventory-tracked products:\n%(lines)s',
                lines='\n'.join(invalid_lines.mapped('description')),
            ))

        # Find incoming picking type
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'incoming'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        if not picking_type:
            raise UserError(_('No incoming stock picking type configured.'))

        # Build PO lines
        po_lines = []
        for line in purchase_lines:
            product = line.subcontract_line_id.product_id
            qty = line.current_qty or 1
            po_lines.append((0, 0, {
                'product_id': product.id,
                'product_uom_id': product.uom_id.id,
                'name': line.description or product.name,
                'product_qty': qty,
                'price_unit': line.current_amount / qty if qty else line.current_amount,
                'date_planned': fields.Date.context_today(self),
                'boq_line_id': (
                    line.subcontract_line_id.boq_line_id.id
                    if line.subcontract_line_id.boq_line_id else False
                ),
                'cost_code_id': (
                    line.subcontract_line_id.cost_code_id.id
                    if line.subcontract_line_id.cost_code_id else False
                ),
                'project_id': self.project_id.id,
                'subcontract_certificate_line_id': line.id,
            }))

        # Create DRAFT PO (user will confirm it manually)
        po = self.env['purchase.order'].create({
            'partner_id': self.subcontractor_id.id,
            'date_order': self.date,
            'company_id': self.company_id.id,
            'order_line': po_lines,
            'picking_type_id': picking_type.id,
            'project_id': self.project_id.id,
            'origin': self.name,
        })

        self.purchase_order_id = po.id
        for po_line in po.order_line.filtered('subcontract_certificate_line_id'):
            po_line.subcontract_certificate_line_id.purchase_line_id = po_line.id
        self.message_post(body=_(
            'Draft Purchase Order %(po)s created for certificate %(cert)s.\n'
            'Please confirm the PO, receive stock at the appropriate warehouse, '
            'then create the vendor bill.',
            po=po.name, cert=self.name,
        ))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Order'),
            'res_model': 'purchase.order',
            'res_id': po.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_create_vendor_bill(self):
        if not (self.env.user.has_group('ff_construction_ultimate.group_construction_accountant')
                or self.env.user.has_group('base.group_system')):
            raise AccessError(_('Only a Construction Accountant can create subcontractor bills.'))
        """Create one routed bill for purchase-backed and service lines.

        Purchase / Stock lines must already have a confirmed PO and completed
        receipt. Their invoice lines keep ``purchase_line_id`` so Odoo retains
        the standard purchase-to-bill traceability. Service lines are added
        directly. Retention and advance deductions are added once to this bill.

        Retention and advance deduction lines are added separately.
        """
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_('Certificate must be approved before creating vendor bill.'))
        if self.vendor_bill_id:
            raise UserError(_('Vendor bill %s already exists.', self.vendor_bill_id.display_name))

        purchase_cert_lines = self.line_ids.filtered(
            lambda line: line.billing_route == 'purchase_stock'
        )
        if purchase_cert_lines:
            if not self.purchase_order_id:
                raise UserError(_(
                    'Create the Purchase Order for Purchase / Stock lines first.'
                ))
            if self.purchase_order_id.state not in ('purchase', 'done'):
                raise UserError(_(
                    'Purchase Order %(po)s must be confirmed before billing.',
                    po=self.purchase_order_id.display_name,
                ))
            for cert_line in purchase_cert_lines:
                purchase_line = cert_line.purchase_line_id
                if not purchase_line or purchase_line.order_id != self.purchase_order_id:
                    raise UserError(_(
                        'Certificate line "%(line)s" is not linked to its Purchase Order line.',
                        line=cert_line.description,
                    ))
                if purchase_line.qty_received + 1e-9 < cert_line.current_qty:
                    raise UserError(_(
                        'Receive Purchase / Stock line "%(line)s" first. '
                        'Certified: %(certified)s, received: %(received)s.',
                        line=cert_line.description,
                        certified=cert_line.current_qty,
                        received=purchase_line.qty_received,
                    ))
                active_invoice_lines = purchase_line.invoice_lines.filtered(
                    lambda line: line.move_id.state != 'cancel'
                )
                if active_invoice_lines:
                    raise UserError(_(
                        'Purchase line "%(line)s" is already present on vendor bill %(bill)s.',
                        line=cert_line.description,
                        bill=active_invoice_lines[:1].move_id.display_name,
                    ))

        journal = self.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        if not journal:
            raise UserError(_('No purchase journal found.'))

        # Build analytic distribution from project's analytic account (if configured)
        analytic_dist = {}
        if self.project_id.analytic_account_id:
            analytic_dist = {str(self.project_id.analytic_account_id.id): 100}

        bill_lines = []
        fallback_account_id = False
        for line in self.line_ids:
            # --- Resolve product (source of truth for account, taxes, UoM) ---
            product = (
                line.subcontract_line_id.product_id
                if line.subcontract_line_id else False
            )

            # Resolve account from an explicit business configuration.
            account_id = False
            if product and product.property_account_expense_id:
                account_id = product.property_account_expense_id.id
            elif (line.subcontract_line_id and line.subcontract_line_id.cost_code_id
                    and line.subcontract_line_id.cost_code_id.default_account_id):
                account_id = line.subcontract_line_id.cost_code_id.default_account_id.id
            else:
                account_id = self.company_id.construction_subcontract_expense_account_id.id
            if not account_id:
                raise UserError(_(
                    'Configure an expense account on product/cost code or set '
                    'the Construction Subcontract Expense Account.'
                ))

            fallback_account_id = account_id or fallback_account_id
            line_vals = {
                'name': line.description or (product.name if product else ''),
                'product_id': product.id if product else False,
                'product_uom_id': (
                    product.uom_id.id if product else False
                ),
                'quantity': line.current_qty or 1,
                'price_unit': line.current_amount / (line.current_qty or 1)
                             if line.current_qty else line.current_amount,
                'account_id': account_id,
                'analytic_distribution': analytic_dist,
                'boq_line_id': (
                    line.subcontract_line_id.boq_line_id.id
                    if line.subcontract_line_id else False
                ),
                'cost_code_id': (
                    line.subcontract_line_id.cost_code_id.id
                    if line.subcontract_line_id else False
                ),
                'project_id': self.project_id.id,
            }
            if line.billing_route == 'purchase_stock':
                purchase_vals = line.purchase_line_id._prepare_account_move_line()
                purchase_vals.update(line_vals)
                purchase_vals['purchase_line_id'] = line.purchase_line_id.id
                line_vals = purchase_vals
            elif product:
                supplier_taxes = product.supplier_taxes_id.filtered(
                    lambda tax: not tax.company_id or tax.company_id == self.company_id
                )
                if not supplier_taxes and self.company_id.construction_default_purchase_tax_id:
                    supplier_taxes = self.company_id.construction_default_purchase_tax_id
                line_vals['tax_ids'] = [(6, 0, supplier_taxes.ids)]
            elif self.company_id.construction_default_purchase_tax_id:
                # No product: apply the configured default purchase VAT
                line_vals['tax_ids'] = [(6, 0, [
                    self.company_id.construction_default_purchase_tax_id.id,
                ])]
            bill_lines.append((0, 0, line_vals))

        if not fallback_account_id:
            raise UserError(_(
                'No expense account could be resolved for the certificate lines.'
            ))

        # Add retention line — retention payable (liability), NO analytic on balance sheet
        if self.retention_amount > 0:
            retention_account = self.company_id.construction_subcontract_retention_account_id
            if not retention_account:
                raise UserError(_(
                    'Configure the Subcontract Retention Payable Account before billing retention.'
                ))
            bill_lines.append((0, 0, {
                'name': _('Retention Deduction — %(cert)s', cert=self.name),
                'quantity': 1,
                'price_unit': -self.retention_amount,
                'account_id': retention_account.id,
                'tax_ids': False,
                'project_id': self.project_id.id,
            }))

        # Add advance deduction line — advance (asset), NO analytic on balance sheet
        if self.advance_deduction_amount > 0:
            advance_account = self.company_id.construction_subcontract_advance_account_id
            if not advance_account:
                raise UserError(_(
                    'Configure the Subcontract Advance Asset Account before billing advance deductions.'
                ))
            bill_lines.append((0, 0, {
                'name': _('Advance Deduction — %(cert)s', cert=self.name),
                'quantity': 1,
                'price_unit': -self.advance_deduction_amount,
                'account_id': advance_account.id,
                'tax_ids': False,
                'project_id': self.project_id.id,
            }))

        # Add withholding tax line (خصم من المنبع) — WHT payable (liability)
        if self.withholding_tax_amount > 0:
            wht_account = self.company_id.construction_subcontract_wht_payable_account_id
            if not wht_account:
                raise UserError(_(
                    'Configure the Subcontract Withholding Tax Payable Account '
                    'before billing withholding tax.'
                ))
            bill_lines.append((0, 0, {
                'name': _('Withholding Tax (خصم من المنبع) — %(cert)s', cert=self.name),
                'quantity': 1,
                'price_unit': -self.withholding_tax_amount,
                'account_id': wht_account.id,
                'tax_ids': False,
                'project_id': self.project_id.id,
            }))

        # Add penalty line — reduces subcontractor cost (credit expense)
        if self.penalty_amount > 0:
            bill_lines.append((0, 0, {
                'name': _('Penalty — %(cert)s', cert=self.name),
                'quantity': 1,
                'price_unit': -self.penalty_amount,
                'account_id': fallback_account_id,
                'tax_ids': False,
                'project_id': self.project_id.id,
            }))

        # Add manual tax line — input VAT owed (liability), so bill reconciles net
        if self.tax_amount > 0:
            tax_account = self.company_id.construction_subcontract_tax_payable_account_id
            if not tax_account:
                raise UserError(_(
                    'Configure the Subcontract Tax Payable Account before '
                    'billing a manual tax amount.'
                ))
            bill_lines.append((0, 0, {
                'name': _('Tax — %(cert)s', cert=self.name),
                'quantity': 1,
                'price_unit': self.tax_amount,
                'account_id': tax_account.id,
                'tax_ids': False,
                'project_id': self.project_id.id,
            }))

        bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.subcontractor_id.id,
            'invoice_date': self.date,
            'journal_id': journal.id,
            'ref': self.name,
            'invoice_line_ids': bill_lines,
            'company_id': self.company_id.id,
            'currency_id': self.currency_id.id,
        })

        self.vendor_bill_id = bill.id
        self.state = 'billed'
        self.message_post(body=_('Vendor bill %(bill)s created for certificate %(cert)s.',
                                 bill=bill.name, cert=self.name))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Vendor Bill'),
            'res_model': 'account.move',
            'res_id': bill.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_reject(self):
        for rec in self:
            if rec.state not in ('submitted', 'engineer_approved', 'accountant_review'):
                raise UserError(_('Cannot reject in current state.'))
            rec.state = 'rejected'
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ('paid',):
                raise UserError(_(
                    'Cannot cancel a paid certificate.\n'
                    'Create a negative certificate to offset this one.'
                ))

            # Handle linked vendor bill
            if rec.vendor_bill_id:
                bill = rec.vendor_bill_id
                if bill.state == 'draft':
                    bill.button_cancel()
                    bill.unlink()
                    rec.vendor_bill_id = False
                    rec.state = 'approved'
                    rec.message_post(body=_(
                        'Draft vendor bill %(bill)s cancelled and deleted. '
                        'Certificate reverted to Approved.',
                        bill=bill.name,
                    ))
                    continue
                elif bill.state == 'posted':
                    raise UserError(_(
                        'Vendor bill %(bill)s is already posted.\n'
                        'Cancel the bill first (creates credit note), '
                        'then cancel this certificate.',
                        bill=bill.name,
                    ))

            # Cancel linked PO if any
            if rec.purchase_order_id and rec.purchase_order_id.state in ('draft', 'sent'):
                rec.purchase_order_id.button_cancel()
                rec.message_post(body=_(
                    'Purchase Order %(po)s cancelled.',
                    po=rec.purchase_order_id.name,
                ))

            if rec.state == 'approved':
                rec.message_post(body=_(
                    '⚠️ Approved certificate cancelled. '
                    'Review project financials.',
                ))

            rec.state = 'cancelled'
        return True

    def action_view_vendor_bill(self):
        self.ensure_one()
        if not self.vendor_bill_id:
            raise UserError(_('No vendor bill linked.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Vendor Bill'),
            'res_model': 'account.move',
            'res_id': self.vendor_bill_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_purchase_order(self):
        self.ensure_one()
        if not self.purchase_order_id:
            raise UserError(_('No purchase order linked.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Order'),
            'res_model': 'purchase.order',
            'res_id': self.purchase_order_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.constrains('period_from', 'period_to')
    def _check_period_dates(self):
        for rec in self:
            if rec.period_from and rec.period_to and rec.period_from > rec.period_to:
                raise ValidationError(_('Period From must be before Period To.'))

    @api.constrains('net_amount', 'penalty_amount')
    def _check_net_not_negative(self):
        for rec in self:
            if rec.net_amount is not None and rec.currency_id.compare_amounts(
                rec.net_amount, 0
            ) < 0:
                raise ValidationError(_(
                    'Net amount cannot be negative. Reduce the penalty, '
                    'retention, or advance deductions, or adjust the gross amount.'
                ))
            if rec.penalty_amount and rec.penalty_amount > rec.gross_amount:
                raise ValidationError(_(
                    'Penalty (%(penalty)s) cannot exceed the gross amount (%(gross)s).',
                    penalty=rec.penalty_amount, gross=rec.gross_amount,
                ))


class ConstructionSubcontractCertificateLine(models.Model):
    _name = 'construction.subcontract.certificate.line'
    _description = 'Certificate Line'
    _order = 'sequence, id'

    certificate_id = fields.Many2one(
        'construction.subcontract.certificate', string='Certificate',
        required=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='certificate_id.company_id', store=True, index=True,
    )
    sequence = fields.Integer(
        default=10,
    )
    subcontract_line_id = fields.Many2one(
        'construction.subcontract.line', string='Subcontract Line',
        required=True,
        domain="[('subcontract_id', '=', parent.subcontract_id)]",
    )
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        related='subcontract_line_id.boq_line_id',
    )
    product_id = fields.Many2one(
        'product.product', string='Product',
        related='subcontract_line_id.product_id',
        help='Product from the BOQ line linked to this certificate line.',
    )
    billing_route = fields.Selection(
        related='subcontract_line_id.billing_route', store=True,
        string='Billing Route', readonly=True,
    )
    purchase_line_id = fields.Many2one(
        'purchase.order.line', string='Purchase Order Line',
        readonly=True, copy=False, ondelete='restrict', index=True,
        help='Purchase line generated for Purchase / Stock certificate lines.',
    )
    description = fields.Char(
        string='Description',
        related='subcontract_line_id.description',
    )
    previous_qty = fields.Float(
        string='Previous Qty',
        digits='Product Unit of Measure',
        compute='_compute_previous', store=True, readonly=False,
    )
    current_qty = fields.Float(
        string='Current Qty',
        digits='Product Unit of Measure', required=True,
    )
    cumulative_qty = fields.Float(
        string='Cumulative Qty',
        digits='Product Unit of Measure',
        compute='_compute_cumulative', store=True,
    )
    unit_price = fields.Monetary(
        string='Unit Price',
        currency_field='currency_id',
        related='subcontract_line_id.unit_price',
    )
    current_amount = fields.Monetary(
        string='Current Amount',
        currency_field='currency_id',
        compute='_compute_current_amount', store=True,
    )
    cumulative_amount = fields.Monetary(
        string='Cumulative Amount',
        currency_field='currency_id',
        compute='_compute_cumulative', store=True,
    )
    remaining_qty = fields.Float(
        string='Remaining Qty',
        digits='Product Unit of Measure',
        compute='_compute_cumulative', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='certificate_id.currency_id',
    )

    @api.depends('subcontract_line_id')
    def _compute_previous(self):
        for line in self:
            line.previous_qty = line.subcontract_line_id.quantity_certified

    @api.depends('previous_qty', 'current_qty')
    def _compute_cumulative(self):
        for line in self:
            line.cumulative_qty = line.previous_qty + line.current_qty
            line.cumulative_amount = line.cumulative_qty * line.unit_price
            line.remaining_qty = (
                line.subcontract_line_id.quantity - line.cumulative_qty
            )

    @api.depends('current_qty', 'unit_price')
    def _compute_current_amount(self):
        for line in self:
            line.current_amount = line.current_qty * line.unit_price

    @api.constrains('current_qty')
    def _check_current_qty(self):
        for line in self:
            if line.current_qty < 0:
                raise ValidationError(_('Current quantity cannot be negative.'))

    @api.model_create_multi
    def create(self, vals_list):
        certificates = self.env['construction.subcontract.certificate'].browse(
            [vals.get('certificate_id') for vals in vals_list if vals.get('certificate_id')]
        )
        if any(certificate.state != 'draft' for certificate in certificates):
            raise UserError(_('Subcontract certificate lines can only be added in draft state.'))
        return super().create(vals_list)

    def write(self, vals):
        technical_fields = {'purchase_line_id'}
        if (
            set(vals) - technical_fields
            and any(line.certificate_id.state != 'draft' for line in self)
        ):
            raise UserError(_('Subcontract certificate lines cannot be changed after submission.'))
        return super().write(vals)

    def unlink(self):
        if any(line.certificate_id.state != 'draft' for line in self):
            raise UserError(_('Subcontract certificate lines cannot be deleted after submission.'))
        return super().unlink()

    @api.constrains('subcontract_line_id', 'certificate_id')
    def _check_line_scope(self):
        for line in self:
            if (
                line.subcontract_line_id
                and line.subcontract_line_id.subcontract_id
                != line.certificate_id.subcontract_id
            ):
                raise ValidationError(_(
                    'The subcontract line must belong to the certificate subcontract.'
                ))


# =============================================================================
# Account Move Extension: Auto-link vendor bills to subcontractor certificates
# =============================================================================
class AccountMove(models.Model):
    _inherit = 'account.move'

    def write(self, vals):
        """When a vendor bill is created/updated and references a certificate,
        auto-link the bill to the certificate and update the certificate state.

        Detection: if move_type = 'in_invoice' and ref matches 'CERT/YYYY/XXXXX',
        find the certificate and set vendor_bill_id + state = 'billed'.
        """
        res = super().write(vals)
        # Only trigger on vendor bills with state changes
        if vals.get('state') == 'posted' or vals.get('ref'):
            self._link_to_subcontract_certificate()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        # Check newly created vendor bills for certificate references
        moves.filtered(
            lambda m: m.move_type == 'in_invoice' and m.ref
        )._link_to_subcontract_certificate()
        return moves

    def _link_to_subcontract_certificate(self):
        """Find and link subcontract certificates by matching ref or purchase order."""
        for move in self:
            if move.move_type != 'in_invoice':
                continue
            cert = self.env['construction.subcontract.certificate']
            # Strategy 1: Match by bill reference (ref = certificate name)
            if move.ref:
                cert = self.env['construction.subcontract.certificate'].search([
                    ('name', '=', move.ref),
                    ('vendor_bill_id', '=', False),
                ], limit=1)
            # Strategy 2: Match by purchase order (bill linked to PO through lines)
            if not cert:
                # In Odoo 19, PO link is via invoice_line_ids → purchase_line_id → order_id
                po = move.invoice_line_ids.purchase_line_id.order_id[:1]
                if po:
                    cert = self.env['construction.subcontract.certificate'].search([
                        ('purchase_order_id', '=', po.id),
                        ('vendor_bill_id', '=', False),
                    ], limit=1)
            if cert:
                cert.write({
                    'vendor_bill_id': move.id,
                    'state': 'billed',
                })
                cert.message_post(body=_(
                    'Vendor bill %(bill)s linked to certificate %(cert)s.',
                    bill=move.name, cert=cert.name,
                ))

    def button_cancel(self):
        """When a vendor bill is cancelled, revert linked certificate to 'approved'."""
        # Find linked certificates before cancelling
        linked_certs = self.env['construction.subcontract.certificate'].search([
            ('vendor_bill_id', 'in', self.ids),
        ])
        res = super().button_cancel()
        # Revert certificates to approved
        for cert in linked_certs:
            cert.write({
                'vendor_bill_id': False,
                'state': 'approved',
            })
            cert.message_post(body=_(
                '⚠️ Vendor bill %(bill)s was cancelled. '
                'Certificate reverted to Approved — you must create a new vendor bill.',
                bill=cert.name,
            ))
        return res
