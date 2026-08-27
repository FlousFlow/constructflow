# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    custody_advance_account_id = fields.Many2one(
        related='company_id.custody_advance_account_id',
        readonly=False,
        string='Custody Advance Account',
        domain="[('company_ids', 'in', company_id), ('account_type', 'in', ['asset_current', 'asset_receivable'])]",
        help='Default account for site custody advances — debited when custody is paid.',
    )
    custody_payment_journal_id = fields.Many2one(
        related='company_id.custody_payment_journal_id',
        readonly=False,
        string='Custody Payment Journal',
        domain="[('company_id', '=', company_id), ('type', 'in', ['cash', 'bank'])]",
        help='Default journal for custody payment entries.',
    )
    construction_client_retention_account_id = fields.Many2one(
        related='company_id.construction_client_retention_account_id',
        readonly=False, string='Client Retention Receivable Account',
    )
    construction_client_advance_account_id = fields.Many2one(
        related='company_id.construction_client_advance_account_id',
        readonly=False, string='Client Advance Liability Account',
    )
    construction_client_deduction_account_id = fields.Many2one(
        related='company_id.construction_client_deduction_account_id',
        readonly=False, string='Client Other Deductions Account',
    )
    construction_progress_income_account_id = fields.Many2one(
        related='company_id.construction_progress_income_account_id',
        readonly=False, string='Construction Progress Income Account',
    )
    construction_subcontract_expense_account_id = fields.Many2one(
        related='company_id.construction_subcontract_expense_account_id',
        readonly=False, string='Construction Subcontract Expense Account',
    )
    construction_project_expense_account_id = fields.Many2one(
        related='company_id.construction_project_expense_account_id',
        readonly=False, string='Construction Project Expense Account',
    )
    construction_subcontract_retention_account_id = fields.Many2one(
        related='company_id.construction_subcontract_retention_account_id',
        readonly=False, string='Subcontract Retention Payable Account',
    )
    construction_subcontract_advance_account_id = fields.Many2one(
        related='company_id.construction_subcontract_advance_account_id',
        readonly=False, string='Subcontract Advance Asset Account',
    )
    construction_subcontract_wht_payable_account_id = fields.Many2one(
        related='company_id.construction_subcontract_wht_payable_account_id',
        readonly=False, string='Subcontract Withholding Tax Payable Account',
    )
    construction_subcontract_tax_payable_account_id = fields.Many2one(
        related='company_id.construction_subcontract_tax_payable_account_id',
        readonly=False, string='Subcontract Tax Payable Account',
    )
    construction_default_sale_tax_id = fields.Many2one(
        related='company_id.construction_default_sale_tax_id',
        readonly=False, string='Default Construction Sale Tax',
    )
    construction_default_purchase_tax_id = fields.Many2one(
        related='company_id.construction_default_purchase_tax_id',
        readonly=False, string='Default Construction Purchase Tax',
    )
