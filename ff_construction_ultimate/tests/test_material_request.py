# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.tests import common, tagged
from odoo.exceptions import UserError


@tagged('post_install', '-at_install', 'constructflow')
class TestMaterialRequest(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        cls.analytic_account = cls.env['account.analytic.account'].create({'plan_id': 1,
            'name': 'Test MR Analytic',
            'company_id': cls.company.id,
        })

        cls.project = cls.env['project.project'].create({
            'name': 'Test MR Project',
            'is_construction_project': True,
            'analytic_account_id': cls.analytic_account.id,
            'construction_state': 'active',
            'budget_control_policy': 'warning_only',
        })

        cls.site = cls.env['construction.site'].create({
            'name': 'Test Site',
            'project_id': cls.project.id,
            'company_id': cls.company.id,
        })

        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.company.id)
        ], limit=1)
        cls.src_location = cls.warehouse.lot_stock_id
        cls.dest_location = cls.env['stock.location'].search([
            ('usage', '=', 'internal'),
            ('company_id', '=', cls.company.id),
        ], limit=1)

        cls.product = cls.env['product.product'].create({
            'name': 'Test Cement',
            'type': 'consu',
            'is_storable': True,
            'uom_id': cls.env.ref('uom.product_uom_unit').id,
        })

        cls.cost_code = cls.env['construction.cost.code'].create({
            'name': 'MR Cost Code',
            'code': 'MR-CC',
            'cost_type': 'material',
            'company_id': cls.company.id,
        })

    def test_01_create_material_request(self):
        """Create a material request and submit/approve."""
        mr = self.env['construction.material.request'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'source_location_id': self.src_location.id,
            'destination_location_id': self.dest_location.id,
            'date_required': '2026-07-01',
            'line_ids': [(0, 0, {
                'product_id': self.product.id,
                'description': 'Cement for foundation',
                'requested_qty': 100,
                'approved_qty': 100,
                'estimated_unit_cost': 50,
                'cost_code_id': self.cost_code.id,
            })],
        })
        self.assertEqual(mr.state, 'draft')
        mr.action_submit()
        self.assertEqual(mr.state, 'submitted')
        mr.action_approve()
        self.assertEqual(mr.state, 'approved')

    def test_02_submit_without_lines(self):
        """Cannot submit without lines."""
        mr = self.env['construction.material.request'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'source_location_id': self.src_location.id,
            'destination_location_id': self.dest_location.id,
        })
        with self.assertRaises(UserError):
            mr.action_submit()

    def test_03_estimated_cost_calculation(self):
        """Test estimated total cost is computed correctly."""
        mr = self.env['construction.material.request'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'source_location_id': self.src_location.id,
            'destination_location_id': self.dest_location.id,
            'line_ids': [(0, 0, {
                'product_id': self.product.id,
                'requested_qty': 100,
                'approved_qty': 80,
                'estimated_unit_cost': 50,
            })],
        })
        line = mr.line_ids[0]
        self.assertEqual(line.estimated_total_cost, 4000)

    def test_04_sequence_generation(self):
        """Test sequence auto-generation."""
        mr = self.env['construction.material.request'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'source_location_id': self.src_location.id,
            'destination_location_id': self.dest_location.id,
        })
        self.assertNotEqual(mr.name, 'New')
        self.assertIn('MR/', mr.name)

    def _create_approved_request(self):
        mr = self.env['construction.material.request'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'source_location_id': self.src_location.id,
            'destination_location_id': self.dest_location.id,
            'line_ids': [(0, 0, {
                'product_id': self.product.id,
                'requested_qty': 10,
                'approved_qty': 10,
                'estimated_unit_cost': 50,
                'cost_code_id': self.cost_code.id,
            })],
        })
        mr.action_submit()
        mr.action_approve()
        return mr

    def test_05_archived_internal_type_creates_transfer(self):
        """One-step warehouses may archive their internal operation type."""
        self.warehouse.int_type_id.active = False
        mr = self._create_approved_request()

        action = mr.action_create_stock_transfer()

        self.assertEqual(action['res_id'], mr.picking_ids.id)
        self.assertEqual(mr.picking_ids.picking_type_id, self.warehouse.int_type_id)
        self.assertEqual(mr.picking_ids.location_id, self.src_location)
        self.assertEqual(mr.picking_ids.location_dest_id, self.dest_location)

    def test_06_missing_internal_type_raises_configuration_error(self):
        mr = self._create_approved_request()
        empty_type = self.env['stock.picking.type']

        with patch.object(type(mr), '_get_picking_type_id', return_value=empty_type):
            with self.assertRaisesRegex(UserError, 'No internal transfer operation type'):
                mr.action_create_stock_transfer()

        self.assertFalse(mr.picking_ids)
