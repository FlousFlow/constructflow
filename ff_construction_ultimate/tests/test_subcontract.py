# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo.tests import common, tagged
from odoo.exceptions import UserError, ValidationError


@tagged('post_install', '-at_install', 'constructflow')
class TestSubcontract(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.expense_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', 'in', ('expense', 'cost_of_revenue')),
        ], limit=1)
        cls.company.construction_subcontract_expense_account_id = cls.expense_account
        cls.company.construction_project_expense_account_id = cls.expense_account

        cls.analytic_account = cls.env['account.analytic.account'].create({'plan_id': 1,
            'name': 'Subcontract Analytic',
            'company_id': cls.company.id,
        })
        cls.project = cls.env['project.project'].create({
            'name': 'Subcontract Project',
            'is_construction_project': True,
            'analytic_account_id': cls.analytic_account.id,
            'construction_state': 'active',
        })
        cls.subcontractor = cls.env['res.partner'].create({
            'name': 'Test Subcontractor Co.',
        })
        cls.cost_code = cls.env['construction.cost.code'].create({
            'name': 'Sub CC',
            'code': 'SUB-CC',
            'cost_type': 'subcontractor',
            'company_id': cls.company.id,
        })
        cls.uom = cls.env.ref('uom.product_uom_unit')

    def _create_subcontract(self):
        return self.env['construction.subcontract'].create({
            'project_id': self.project.id,
            'subcontractor_id': self.subcontractor.id,
            'start_date': '2026-01-01',
            'retention_rate': 10.0,
            'advance_payment_rate': 15.0,
            'advance_payment_amount': 150000,
            'line_ids': [(0, 0, {
                'description': 'Concrete Works',
                'uom_id': self.uom.id,
                'quantity': 1000,
                'unit_price': 500,
                'cost_code_id': self.cost_code.id,
            }), (0, 0, {
                'description': 'Steel Fixing',
                'uom_id': self.uom.id,
                'quantity': 500,
                'unit_price': 300,
                'cost_code_id': self.cost_code.id,
            })],
        })

    def _create_routed_subcontract(self):
        stock_product = self.env['product.product'].create({
            'name': 'Certificate Stock Material',
            'type': 'consu',
            'is_storable': True,
        })
        service_product = self.env['product.product'].create({
            'name': 'Certificate Installation Service',
            'type': 'service',
        })
        stock_boq = self.env['construction.boq.line'].create({
            'name': 'Supply Material',
            'item_code': 'SUB-ROUTE-MAT',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'product_id': stock_product.id,
            'product_type': 'consu',
            'is_storable': True,
            'uom_id': self.uom.id,
            'quantity_contract': 10,
            'unit_estimated_cost': 100,
        })
        service_boq = self.env['construction.boq.line'].create({
            'name': 'Installation Service',
            'item_code': 'SUB-ROUTE-SRV',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'product_id': service_product.id,
            'product_type': 'service',
            'is_storable': False,
            'uom_id': self.uom.id,
            'quantity_contract': 5,
            'unit_estimated_cost': 200,
        })
        subcontract = self.env['construction.subcontract'].create({
            'project_id': self.project.id,
            'subcontractor_id': self.subcontractor.id,
            'company_id': self.company.id,
            'start_date': '2026-01-01',
            'line_ids': [
                (0, 0, {
                    'description': stock_boq.name,
                    'boq_line_id': stock_boq.id,
                    'uom_id': self.uom.id,
                    'quantity': 10,
                    'unit_price': 100,
                    'cost_code_id': self.cost_code.id,
                }),
                (0, 0, {
                    'description': service_boq.name,
                    'boq_line_id': service_boq.id,
                    'uom_id': self.uom.id,
                    'quantity': 5,
                    'unit_price': 200,
                    'cost_code_id': self.cost_code.id,
                }),
            ],
        })
        return subcontract, stock_boq, service_boq

    def test_01_subcontract_creation(self):
        sub = self._create_subcontract()
        self.assertEqual(sub.state, 'draft')
        self.assertAlmostEqual(sub.contract_amount, 650000)
        sub.action_approve()
        self.assertEqual(sub.state, 'approved')
        sub.action_activate()
        self.assertEqual(sub.state, 'active')

    def test_02_certificate_flow(self):
        sub = self._create_subcontract()
        sub.action_approve()
        sub.action_activate()

        cert = self.env['construction.subcontract.certificate'].create({
            'subcontract_id': sub.id,
            'date': '2026-06-25',
        })
        line1 = sub.line_ids[0]
        self.env['construction.subcontract.certificate.line'].create({
            'certificate_id': cert.id,
            'subcontract_line_id': line1.id,
            'current_qty': 200,
        })

        self.assertAlmostEqual(cert.gross_amount, 100000)
        self.assertAlmostEqual(cert.retention_amount, 10000)
        self.assertAlmostEqual(cert.advance_deduction_amount, 15000)
        self.assertAlmostEqual(cert.net_amount, 75000)

    def test_03_cannot_certify_beyond_contract(self):
        sub = self._create_subcontract()
        sub.action_approve()
        sub.action_activate()

        cert = self.env['construction.subcontract.certificate'].create({
            'subcontract_id': sub.id,
            'date': '2026-06-25',
        })
        line1 = sub.line_ids[0]
        self.env['construction.subcontract.certificate.line'].create({
            'certificate_id': cert.id,
            'subcontract_line_id': line1.id,
            'current_qty': 2000,  # exceeds contract
        })
        cert.action_submit()
        with self.assertRaises(UserError):
            cert.action_engineer_approve()

    def test_04_retention_and_advance_zero(self):
        sub = self._create_subcontract()
        sub.write({'retention_rate': 0, 'advance_payment_rate': 0, 'advance_payment_amount': 0})
        sub.action_approve()
        sub.action_activate()

        cert = self.env['construction.subcontract.certificate'].create({
            'subcontract_id': sub.id,
        })
        self.env['construction.subcontract.certificate.line'].create({
            'certificate_id': cert.id,
            'subcontract_line_id': sub.line_ids[0].id,
            'current_qty': 100,
        })
        self.assertAlmostEqual(cert.retention_amount, 0)
        self.assertAlmostEqual(cert.advance_deduction_amount, 0)
        self.assertAlmostEqual(cert.net_amount, cert.gross_amount)

    def test_05_subcontract_approval_requires_lines(self):
        sub = self.env['construction.subcontract'].create({
            'project_id': self.project.id,
            'subcontractor_id': self.subcontractor.id,
            'start_date': '2026-01-01',
        })
        with self.assertRaises(UserError):
            sub.action_approve()

    def test_06_positive_quantities(self):
        with self.assertRaises(ValidationError):
            self.env['construction.subcontract.line'].create({
                'subcontract_id': self._create_subcontract().id,
                'description': 'Bad Line',
                'quantity': -10,
                'unit_price': 100,
            })

    def test_07_billing_route_is_inherited_from_boq(self):
        subcontract, stock_boq, service_boq = self._create_routed_subcontract()

        self.assertEqual(stock_boq.billing_route, 'purchase_stock')
        self.assertEqual(service_boq.billing_route, 'direct_service')
        self.assertEqual(subcontract.line_ids[0].billing_route, 'purchase_stock')
        self.assertEqual(subcontract.line_ids[1].billing_route, 'direct_service')

    def test_08_purchase_order_contains_only_purchase_routed_lines(self):
        subcontract, _stock_boq, _service_boq = self._create_routed_subcontract()
        certificate = self.env['construction.subcontract.certificate'].create({
            'subcontract_id': subcontract.id,
            'state': 'approved',
            'line_ids': [
                (0, 0, {
                    'subcontract_line_id': subcontract.line_ids[0].id,
                    'current_qty': 2,
                }),
                (0, 0, {
                    'subcontract_line_id': subcontract.line_ids[1].id,
                    'current_qty': 1,
                }),
            ],
        })

        with self.assertRaises(UserError):
            certificate.action_create_vendor_bill()

        certificate.action_create_purchase_order()
        self.assertEqual(len(certificate.purchase_order_id.order_line), 1)
        self.assertEqual(
            certificate.purchase_order_id.order_line.product_id,
            subcontract.line_ids[0].product_id,
        )
        self.assertTrue(certificate.line_ids[0].purchase_line_id)
        self.assertFalse(certificate.line_ids[1].purchase_line_id)

        with self.assertRaises(UserError):
            certificate.action_create_vendor_bill()

    def test_09_direct_service_creates_bill_without_purchase_link(self):
        subcontract, _stock_boq, _service_boq = self._create_routed_subcontract()
        certificate = self.env['construction.subcontract.certificate'].create({
            'subcontract_id': subcontract.id,
            'state': 'approved',
            'line_ids': [(0, 0, {
                'subcontract_line_id': subcontract.line_ids[1].id,
                'current_qty': 1,
            })],
        })

        certificate.action_create_vendor_bill()

        self.assertEqual(certificate.state, 'billed')
        self.assertTrue(certificate.vendor_bill_id)
        service_lines = certificate.vendor_bill_id.invoice_line_ids.filtered(
            lambda line: line.price_subtotal > 0
        )
        self.assertTrue(service_lines)
        self.assertFalse(service_lines.purchase_line_id)
