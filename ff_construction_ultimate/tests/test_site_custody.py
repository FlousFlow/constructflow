# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo.tests import common, tagged
from odoo.exceptions import UserError


@tagged('post_install', '-at_install', 'constructflow')
class TestSiteCustody(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        cls.analytic_account = cls.env['account.analytic.account'].create({'plan_id': 1,
            'name': 'Custody Analytic',
            'company_id': cls.company.id,
        })
        cls.project = cls.env['project.project'].create({
            'name': 'Custody Project',
            'is_construction_project': True,
            'analytic_account_id': cls.analytic_account.id,
            'construction_state': 'active',
        })
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Custodian',
        })
        cls.cost_code = cls.env['construction.cost.code'].create({
            'name': 'Custody CC',
            'code': 'CUST-CC',
            'cost_type': 'site_expense',
            'company_id': cls.company.id,
        })
        cls.expense_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', 'in', ('expense', 'cost_of_revenue')),
        ], limit=1)
        cls.custody_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', '=', 'asset_current'),
        ], limit=1)
        cls.payment_journal = cls.env['account.journal'].search([
            ('company_id', '=', cls.company.id),
            ('type', 'in', ('cash', 'bank')),
        ], limit=1)
        cls.company.write({
            'custody_advance_account_id': cls.custody_account.id,
            'custody_payment_journal_id': cls.payment_journal.id,
        })
        cls.cost_code.default_account_id = cls.expense_account

    def test_01_custody_flow(self):
        """Full custody lifecycle."""
        custody = self.env['construction.site.custody'].create({
            'project_id': self.project.id,
            'partner_id': self.partner.id,
            'requested_amount': 5000,
            'date_due': '2026-07-15',
        })
        self.assertEqual(custody.state, 'draft')
        custody.action_submit()
        self.assertEqual(custody.state, 'submitted')
        custody.action_approve()
        self.assertEqual(custody.state, 'approved')
        custody.action_register_payment()
        self.assertEqual(custody.state, 'paid')

    def test_02_settlement_lines(self):
        """Test settlement lines and amount tracking."""
        custody = self.env['construction.site.custody'].create({
            'project_id': self.project.id,
            'partner_id': self.partner.id,
            'requested_amount': 5000,
            'date_due': '2026-07-15',
        })
        custody.action_submit()
        custody.action_approve()
        custody.action_register_payment()

        self.env['construction.site.custody.settlement.line'].create({
            'custody_id': custody.id,
            'date': '2026-06-20',
            'description': 'Cement purchase',
            'amount': 3000,
            'cost_code_id': self.cost_code.id,
            'account_id': self.expense_account.id,
        })
        custody.action_submit_settlement()
        custody.action_approve_settlement()
        self.assertEqual(custody.settled_amount, 3000)
        self.assertEqual(custody.remaining_amount, 2000)
        self.assertEqual(custody.state, 'partially_settled')

    def test_03_positive_amounts(self):
        """Test amount validation."""
        from odoo.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            self.env['construction.site.custody'].create({
                'project_id': self.project.id,
                'partner_id': self.partner.id,
                'requested_amount': -100,
            })

    def test_04_cannot_submit_settled(self):
        custody = self.env['construction.site.custody'].create({
            'project_id': self.project.id,
            'partner_id': self.partner.id,
            'requested_amount': 1000,
        })
        custody.action_submit()
        custody.action_approve()
        custody.action_register_payment()
        self.env['construction.site.custody.settlement.line'].create({
            'custody_id': custody.id,
            'date': '2026-06-20',
            'description': 'Test',
            'amount': 1000,
            'account_id': self.expense_account.id,
        })
        custody.action_submit_settlement()
        custody.action_approve_settlement()
        self.assertEqual(custody.state, 'settled')
