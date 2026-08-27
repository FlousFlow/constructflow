# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo.tests import common, tagged
from odoo.exceptions import UserError, ValidationError


@tagged('post_install', '-at_install', 'constructflow')
class TestConstructionBase(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.currency = cls.company.currency_id

        cls.analytic_account = cls.env['account.analytic.account'].create({'plan_id': 1,
            'name': 'Test Construction Project Analytic',
            'company_id': cls.company.id,
        })

        cls.project = cls.env['project.project'].create({
            'name': 'Test Construction Project',
            'is_construction_project': True,
            'construction_project_code': 'TCP-001',
            'analytic_account_id': cls.analytic_account.id,
            'construction_state': 'draft',
            'contract_value': 1000000.0,
            'budget_control_policy': 'warning_only',
            'budget_tolerance_percent': 5.0,
        })

        cls.cost_code_material = cls.env['construction.cost.code'].create({
            'name': 'Test Materials',
            'code': 'TEST-MAT',
            'cost_type': 'material',
            'company_id': cls.company.id,
        })
        cls.cost_code_labor = cls.env['construction.cost.code'].create({
            'name': 'Test Labor',
            'code': 'TEST-LAB',
            'cost_type': 'labor',
            'company_id': cls.company.id,
        })

        cls.site = cls.env['construction.site'].create({
            'name': 'Main Site',
            'project_id': cls.project.id,
            'company_id': cls.company.id,
        })

    def test_01_construction_project_requires_analytic(self):
        project = self.env['project.project'].create({
            'name': 'No Analytic Provided',
            'is_construction_project': True,
            'analytic_account_id': False,
        })
        self.assertTrue(project.analytic_account_id)

    def test_02_auto_create_analytic(self):
        project = self.env['project.project'].create({
            'name': 'Auto Analytic Project',
            'is_construction_project': True,
        })
        self.assertTrue(project.analytic_account_id)
        self.assertTrue(project.stock_location_id)
        self.assertEqual(project.stock_location_id.usage, 'internal')
        self.assertEqual(project.stock_location_id.company_id, project.company_id)
        site = self.env['construction.site'].create({
            'name': 'Auto-location Site',
            'project_id': project.id,
        })
        self.assertEqual(site.location_id, project.stock_location_id)

    def test_03_cost_code_hierarchy(self):
        child = self.env['construction.cost.code'].create({
            'name': 'Child Code',
            'code': 'TEST-CHILD',
            'cost_type': 'material',
            'parent_id': self.cost_code_material.id,
            'company_id': self.company.id,
        })
        self.assertIn(child, self.cost_code_material.child_ids)

    def test_04_cost_code_cannot_be_own_parent(self):
        with self.assertRaises(UserError):
            self.cost_code_material.parent_id = self.cost_code_material

    def test_05_site_company_match(self):
        other_company = self.env['res.company'].create({'name': 'Other Co'})
        with self.assertRaises(ValidationError):
            self.env['construction.site'].create({
                'name': 'Bad Site',
                'project_id': self.project.id,
                'company_id': other_company.id,
            })

    def test_06_retention_rate_validation(self):
        with self.assertRaises(ValidationError):
            self.project.retention_rate = 150

    def test_07_cost_code_display_name(self):
        self.assertIn(self.cost_code_material.code, self.cost_code_material.display_name)

    def test_08_site_display_name(self):
        self.assertIn(self.project.name, self.site.display_name)
