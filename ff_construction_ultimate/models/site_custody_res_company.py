# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    custody_advance_account_id = fields.Many2one(
        'account.account', string='Custody Advance Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['asset_current', 'asset_receivable'])]",
        help='Required account for site custody advances (debit when paid).',
    )
    custody_payment_journal_id = fields.Many2one(
        'account.journal', string='Custody Payment Journal',
        domain="[('company_id', '=', id), ('type', 'in', ['cash', 'bank'])]",
        help='Default journal for custody payment entries.',
    )
    construction_client_retention_account_id = fields.Many2one(
        'account.account', string='Client Retention Receivable Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['asset_current', 'asset_receivable'])]",
        help='Debited on client invoices for retention withheld from the collectible amount.',
    )
    construction_client_advance_account_id = fields.Many2one(
        'account.account', string='Client Advance Liability Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['liability_current', 'liability_payable'])]",
        help='Debited when a client advance is recovered through a progress invoice.',
    )
    construction_client_deduction_account_id = fields.Many2one(
        'account.account', string='Client Other Deductions Account',
        domain="[('company_ids', 'in', id)]",
        help='Account used for other deductions on client progress invoices.',
    )
    construction_progress_income_account_id = fields.Many2one(
        'account.account', string='Construction Progress Income Account',
        domain="[('company_ids', 'in', id), ('account_type', '=', 'income')]",
        help='Explicit fallback income account for client progress invoices.',
    )
    construction_subcontract_expense_account_id = fields.Many2one(
        'account.account', string='Construction Subcontract Expense Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['expense', 'cost_of_revenue'])]",
        help='Explicit fallback expense account for direct subcontract services.',
    )
    construction_project_expense_account_id = fields.Many2one(
        'account.account', string='Construction Project Expense Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['expense', 'cost_of_revenue'])]",
        help='Explicit fallback expense account for labor, equipment, and '
             'other project costs when the cost code has no default account.',
    )
    construction_subcontract_retention_account_id = fields.Many2one(
        'account.account', string='Subcontract Retention Payable Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['liability_current', 'liability_payable'])]",
        help='Required liability account for retention deducted from subcontractor bills.',
    )
    construction_subcontract_advance_account_id = fields.Many2one(
        'account.account', string='Subcontract Advance Asset Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['asset_current', 'asset_receivable'])]",
        help='Required asset account for subcontractor advance deductions.',
    )
    construction_subcontract_wht_payable_account_id = fields.Many2one(
        'account.account', string='Subcontract Withholding Tax Payable Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['liability_current', 'liability_payable'])]",
        help='Egyptian withholding tax (خصم من المنبع) payable account. '
             'Deducted from subcontractor bills and remitted to the Tax Authority.',
    )
    construction_subcontract_tax_payable_account_id = fields.Many2one(
        'account.account', string='Subcontract Tax Payable Account',
        domain="[('company_ids', 'in', id), ('account_type', 'in', ['liability_current', 'liability_payable'])]",
        help='Account for the manual tax amount entered on subcontract '
             'certificates (input VAT owed on the subcontractor bill).',
    )
    construction_default_sale_tax_id = fields.Many2one(
        'account.tax', string='Default Construction Sale Tax',
        domain="[('type_tax_use', '=', 'sale'), ('company_id', 'in', [id, False])]",
        help='Default VAT (e.g. Egyptian 14%) applied to client progress '
             'certificates and invoices.',
    )
    construction_default_purchase_tax_id = fields.Many2one(
        'account.tax', string='Default Construction Purchase Tax',
        domain="[('type_tax_use', '=', 'purchase'), ('company_id', 'in', [id, False])]",
        help='Default VAT applied to direct-service subcontractor bills when '
             'the product has no supplier tax configured.',
    )
