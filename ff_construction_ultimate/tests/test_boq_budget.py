# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.tests import common, tagged
from odoo.exceptions import UserError, ValidationError


@tagged('post_install', '-at_install', 'constructflow')
class TestBoqBudget(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id

        cls.analytic_account = cls.env['account.analytic.account'].create({'plan_id': 1,
            'name': 'Test BOQ Analytic',
            'company_id': cls.company.id,
        })

        cls.project = cls.env['project.project'].create({
            'name': 'Test BOQ Project',
            'is_construction_project': True,
            'analytic_account_id': cls.analytic_account.id,
            'construction_state': 'active',
            'contract_value': 1000000.0,
            'budget_control_policy': 'warning_only',
            'budget_tolerance_percent': 5.0,
        })

        cls.cost_code = cls.env['construction.cost.code'].create({
            'name': 'BOQ Cost Code',
            'code': 'BOQ-CC',
            'cost_type': 'material',
            'company_id': cls.company.id,
        })

        cls.uom_unit = cls.env.ref('uom.product_uom_unit')

    def test_01_boq_line_create(self):
        """Create a BOQ line and verify computed fields."""
        line = self.env['construction.boq.line'].create({
            'name': 'Test BOQ Item',
            'item_code': 'BOQ-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'cost_code_id': self.cost_code.id,
            'uom_id': self.uom_unit.id,
            'quantity_contract': 100,
            'unit_sale_price': 5000,
            'unit_estimated_cost': 3500,
        })

        self.assertEqual(line.total_contract_amount, 500000)
        self.assertEqual(line.total_estimated_cost, 350000)
        self.assertEqual(line.target_margin_amount, 150000)
        # Percentage widgets use a 0-1 ratio in Odoo 19.
        self.assertAlmostEqual(line.target_margin_percent, 0.30, places=2)
        self.assertEqual(line.actual_total_cost, 0)
        self.assertEqual(line.committed_total_cost, 0)

    def test_02_boq_section(self):
        """Test BOQ section line."""
        section = self.env['construction.boq.line'].create({
            'name': 'Section A - Civil Works',
            'item_code': 'SEC-A',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'section': True,
        })
        self.assertTrue(section.section)

    def test_03_boq_non_negative_validation(self):
        """Test non-negative validation."""
        with self.assertRaises(ValidationError):
            self.env['construction.boq.line'].create({
                'name': 'Negative Qty',
                'item_code': 'NQ-001',
                'project_id': self.project.id,
                'company_id': self.company.id,
                'quantity_contract': -10,
            })

    def test_04_boq_self_parent_validation(self):
        """Test cannot be own parent."""
        line = self.env['construction.boq.line'].create({
            'name': 'Test Item',
            'item_code': 'SELF-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
        })
        with self.assertRaises(UserError):
            line.parent_id = line

    def test_05_boq_revised_quantity(self):
        """Test revised quantity takes precedence."""
        line = self.env['construction.boq.line'].create({
            'name': 'Revised Qty Item',
            'item_code': 'REV-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'quantity_contract': 100,
            'quantity_revised': 150,
            'unit_sale_price': 5000,
            'unit_estimated_cost': 3500,
        })
        self.assertEqual(line.total_contract_amount, 750000)
        self.assertEqual(line.total_estimated_cost, 525000)

    def test_06_boq_zero_division_safe(self):
        """Test margin percent when contract amount is zero."""
        line = self.env['construction.boq.line'].create({
            'name': 'Zero Amount Item',
            'item_code': 'ZERO-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'quantity_contract': 100,
            'unit_sale_price': 0,
            'unit_estimated_cost': 0,
        })
        self.assertEqual(line.target_margin_percent, 0.0)
        self.assertEqual(line.cost_variance_percent, 0.0)

    def test_07_boq_remaining_budget(self):
        """Test remaining budget calculation."""
        line = self.env['construction.boq.line'].create({
            'name': 'Budget Test Item',
            'item_code': 'BUD-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'quantity_contract': 100,
            'unit_estimated_cost': 3500,
            'unit_sale_price': 5000,
        })
        self.assertEqual(line.remaining_budget, 350000)

    def test_08_boq_approval_flow(self):
        """Test BOQ approval state flow."""
        line = self.env['construction.boq.line'].create({
            'name': 'Approval Test',
            'item_code': 'APP-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
        })
        self.assertEqual(line.state, 'draft')
        line.action_approve()
        self.assertEqual(line.state, 'approved')
        line.action_lock()
        self.assertEqual(line.state, 'locked')

    def test_09_contract_boq_reconciliation_variance(self):
        line = self.env['construction.boq.line'].create({
            'name': 'Contract Reconciliation',
            'item_code': 'REC-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'quantity_contract': 10,
            'unit_sale_price': 20_000,
        })
        self.project._compute_boq_totals()
        self.project._compute_boq_contract_variance()
        self.assertEqual(line.total_contract_amount, 200_000)
        self.assertEqual(self.project.boq_contract_variance, 800_000)

    def test_10_client_certificate_drives_poc_revenue(self):
        line = self.env['construction.boq.line'].create({
            'name': 'POC Client Work',
            'item_code': 'POC-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'quantity_contract': 100,
            'unit_sale_price': 1_000,
        })
        self.env['construction.certificate'].create({
            'name': 'CLIENT-POC-001',
            'project_id': self.project.id,
            'state': 'approved',
            'line_ids': [Command.create({
                'boq_line_id': line.id,
                'description': line.name,
                'current_qty': 25,
                'unit_price': 1_000,
            })],
        })
        line._compute_quantity_done()
        line._compute_progress_percent()
        line._compute_revenue()
        self.assertEqual(line.quantity_done, 25)
        self.assertAlmostEqual(line.progress_percent, 0.25)
        self.assertEqual(line.poc_earned_revenue, 25_000)

    def test_11_actual_cost_categories_reconcile_to_total(self):
        line = self.env['construction.boq.line'].create({
            'name': 'Cost Reconciliation',
            'item_code': 'COST-REC-001',
            'project_id': self.project.id,
            'company_id': self.company.id,
        })
        line._compute_actual_costs()
        categories = (
            line.actual_material_cost
            + line.actual_subcontractor_cost
            + line.actual_labor_cost
            + line.actual_equipment_cost
            + line.actual_site_expense_cost
            + line.actual_overhead_cost
        )
        self.assertEqual(line.actual_total_cost, categories)
