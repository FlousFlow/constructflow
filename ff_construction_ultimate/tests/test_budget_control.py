# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo.tests import common, tagged


@tagged('post_install', '-at_install', 'constructflow')
class TestBudgetControl(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        cls.analytic_account = cls.env['account.analytic.account'].create({'plan_id': 1,
            'name': 'Budget Control Analytic',
            'company_id': cls.company.id,
        })

        cls.uom_unit = cls.env.ref('uom.product_uom_unit')

    def _create_project(self, policy):
        return self.env['project.project'].create({
            'name': f'Project {policy}',
            'is_construction_project': True,
            'analytic_account_id': self.analytic_account.id,
            'construction_state': 'active',
            'budget_control_policy': policy,
            'budget_tolerance_percent': 0.0,
        })

    def _create_boq_line(self, project, estimated_cost=350000):
        return self.env['construction.boq.line'].create({
            'name': f'BOQ Item {estimated_cost}',
            'item_code': f'BC-{estimated_cost}',
            'project_id': project.id,
            'company_id': self.company.id,
            'quantity_contract': 100,
            'unit_estimated_cost': estimated_cost / 100,
            'unit_sale_price': estimated_cost / 100 * 1.3,
            'uom_id': self.uom_unit.id,
        })

    def test_01_no_control_always_allows(self):
        project = self._create_project('no_control')
        line = self._create_boq_line(project, 350000)
        allowed, status, msg = line.check_budget(500000)
        self.assertTrue(allowed)
        self.assertEqual(status, 'over_budget')

    def test_02_warning_only_shows_warning(self):
        project = self._create_project('warning_only')
        line = self._create_boq_line(project, 350000)
        allowed, status, msg = line.check_budget(500000)
        self.assertTrue(allowed)
        self.assertEqual(status, 'over_budget')

    def test_03_block_over_budget_blocks(self):
        project = self._create_project('block_over_budget')
        line = self._create_boq_line(project, 350000)
        allowed, status, msg = line.check_budget(500000)
        self.assertFalse(allowed)
        self.assertEqual(status, 'blocked')

    def test_04_manager_approval_requires_approval(self):
        project = self._create_project('manager_approval')
        line = self._create_boq_line(project, 350000)
        allowed, status, msg = line.check_budget(500000)
        self.assertTrue(allowed)
        self.assertEqual(status, 'manager_approval')

    def test_05_within_budget_allows(self):
        project = self._create_project('block_over_budget')
        line = self._create_boq_line(project, 500000)
        allowed, status, msg = line.check_budget(100000)
        self.assertTrue(allowed)
        self.assertEqual(status, 'ok')

    def test_06_budget_status_colors(self):
        project = self._create_project('warning_only')
        line = self._create_boq_line(project, 350000)
        # No costs yet
        self.assertEqual(line._get_budget_status(), 'success')
