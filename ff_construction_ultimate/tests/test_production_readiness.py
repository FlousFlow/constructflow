# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import common, tagged


@tagged('post_install', '-at_install', 'constructflow')
class TestProductionReadiness(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.client = cls.env['res.partner'].create({'name': 'Production Gate Client'})
        cls.project = cls.env['project.project'].create({
            'name': 'Production Gate Project',
            'is_construction_project': True,
            'client_id': cls.client.id,
            'contract_value': 1_000_000,
            'retention_rate': 5,
        })
        cls.income_account = cls.env['account.account'].search([
            ('account_type', '=', 'income'),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        cls.expense_account = cls.env['account.account'].search([
            ('account_type', 'in', ('expense', 'cost_of_revenue')),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        cls.retention_account = cls.env['account.account'].search([
            ('account_type', '=', 'asset_current'),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        cls.advance_account = cls.env['account.account'].search([
            ('account_type', '=', 'liability_current'),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        cls.deduction_account = cls.env['account.account'].search([
            ('account_type', '=', 'asset_current'),
            ('company_ids', 'in', cls.company.id),
            ('id', '!=', cls.retention_account.id),
        ], limit=1) or cls.retention_account
        cls.company.write({
            'construction_progress_income_account_id': cls.income_account.id,
            'construction_subcontract_expense_account_id': cls.expense_account.id,
            'construction_project_expense_account_id': cls.expense_account.id,
            'construction_client_retention_account_id': cls.retention_account.id,
            'construction_client_advance_account_id': cls.advance_account.id,
            'construction_client_deduction_account_id': cls.deduction_account.id,
        })
        cls.sale_tax = cls.env['account.tax'].create({
            'name': 'Production Gate VAT 14%',
            'amount_type': 'percent',
            'amount': 14,
            'type_tax_use': 'sale',
            'company_id': cls.company.id,
        })
        cls.client_advance = cls.env['construction.advance'].create({
            'project_id': cls.project.id,
            'amount': 100_000,
            'recovery_percent': 10,
            'state': 'received',
        })

    def _certificate(self, **extra):
        values = {
            'project_id': self.project.id,
            'current_certified': 100_000,
            'advance_id': self.client_advance.id,
            'advance_recovery': 10_000,
            'other_deductions': 2_000,
            'tax_ids': [Command.set(self.sale_tax.ids)],
            'state': 'approved',
            'line_ids': [Command.create({
                'description': 'Certified construction work',
                'current_qty': 1,
                'unit_price': 100_000,
            })],
        }
        values.update(extra)
        return self.env['construction.certificate'].create(values)

    def test_01_client_invoice_matches_certificate_net(self):
        certificate = self._certificate()
        certificate.action_create_invoice()
        invoice = certificate.invoice_id

        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(invoice.company_id, self.company)
        self.assertAlmostEqual(invoice.amount_untaxed, 83_000)
        self.assertAlmostEqual(invoice.amount_tax, 14_000)
        self.assertAlmostEqual(invoice.amount_total, 97_000)
        self.assertAlmostEqual(certificate.net_amount, invoice.amount_total)
        self.assertEqual(
            invoice.invoice_line_ids.filtered(
                lambda line: line.account_id == self.retention_account
                and line.price_unit < 0
            ).price_unit,
            -5_000,
        )
        self.assertEqual(
            invoice.invoice_line_ids.filtered(
                lambda line: line.account_id == self.advance_account
            ).price_unit,
            -10_000,
        )

    def test_02_retention_release_creates_collectible_invoice(self):
        retention = self.env['construction.retention'].create({
            'project_id': self.project.id,
            'amount': 5_000,
            'release_date': fields.Date.today() - timedelta(days=1),
        })
        retention.action_release()

        self.assertEqual(retention.state, 'release_invoiced')
        self.assertEqual(retention.release_invoice_id.move_type, 'out_invoice')
        self.assertAlmostEqual(retention.release_invoice_id.amount_total, 5_000)
        self.assertEqual(
            retention.release_invoice_id.invoice_line_ids.account_id,
            self.retention_account,
        )

    def test_03_basic_user_cannot_approve_client_certificate(self):
        basic_user = self.env['res.users'].create({
            'name': 'Construction Basic User',
            'login': 'construction-basic-production-gate',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('ff_construction_ultimate.group_construction_user').id,
            ])],
        })
        certificate = self._certificate(state='submitted')
        with self.assertRaises(AccessError):
            certificate.with_user(basic_user).action_approve()

    def test_04_document_rule_requires_matching_document_type(self):
        document_type = self.env['construction.document.type'].create({
            'name': 'Signed Engineer Approval',
            'code': 'TEST-SIGNED-ENGINEER',
        })
        self.env['construction.required.document.rule'].create({
            'name': 'Signed Engineer Approval Required',
            'model_name': 'construction.certificate',
            'document_type_id': document_type.id,
            'project_id': self.project.id,
            'company_id': self.company.id,
        })
        certificate = self._certificate(state='submitted')
        unrelated_attachment = self.env['ir.attachment'].create({
            'name': 'unrelated.pdf',
            'raw': b'unrelated',
            'res_model': certificate._name,
            'res_id': certificate.id,
        })
        with self.assertRaises(UserError):
            certificate.action_approve()

        unrelated_attachment.construction_document_type_id = document_type
        # System user bypasses role checks but not required-document validation.
        certificate.action_approve()
        self.assertEqual(certificate.state, 'approved')

    def test_05_company_rule_hides_other_company_contract(self):
        other_company = self.env['res.company'].create({'name': 'Production Gate Other Company'})
        other_project = self.env['project.project'].with_company(other_company).with_context(
            allowed_company_ids=[self.company.id, other_company.id]
        ).create({
            'name': 'Other Company Construction Project',
            'is_construction_project': True,
            'company_id': other_company.id,
        })
        other_contract = self.env['construction.contract'].with_company(other_company).with_context(
            allowed_company_ids=[self.company.id, other_company.id]
        ).create({
            'project_id': other_project.id,
            'partner_id': self.client.id,
            'contract_value': 50_000,
            'company_id': other_company.id,
        })
        basic_user = self.env['res.users'].create({
            'name': 'Single Company Construction User',
            'login': 'single-company-construction-production-gate',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('ff_construction_ultimate.group_construction_user').id,
            ])],
        })
        visible = self.env['construction.contract'].with_user(basic_user).search([
            ('id', '=', other_contract.id),
        ])
        self.assertFalse(visible)

    def test_06_basic_user_cannot_force_approved_state(self):
        basic_user = self.env['res.users'].create({
            'name': 'State Guard Construction User',
            'login': 'state-guard-construction-production-gate',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('ff_construction_ultimate.group_construction_user').id,
            ])],
        })
        certificate = self._certificate(state='submitted')
        with self.assertRaises(AccessError):
            certificate.with_user(basic_user).write({'state': 'approved'})

    def test_07_changed_certificate_invoice_cannot_be_posted(self):
        certificate = self._certificate()
        certificate.action_create_invoice()
        work_line = certificate.invoice_id.invoice_line_ids.filtered(
            lambda line: line.price_unit > 0
        )[:1]
        work_line.price_unit = 101_000

        with self.assertRaises(UserError):
            certificate.invoice_id.action_post()

    def test_08_cancelling_invoice_reopens_certificate(self):
        certificate = self._certificate()
        certificate.action_create_invoice()
        invoice = certificate.invoice_id

        invoice.button_cancel()

        self.assertEqual(certificate.state, 'approved')
        self.assertFalse(certificate.invoice_id)

    def test_09_subcontract_selector_is_scoped_to_project_context(self):
        view = self.env['construction.subcontract.certificate'].get_view(
            view_id=self.env.ref(
                'ff_construction_ultimate.view_construction_subcontract_certificate_form'
            ).id,
            view_type='form',
        )

        self.assertIn("context.get('default_project_id')", view['arch'])
        self.assertIn("('project_id', '=', context.get('default_project_id'))", view['arch'])

    def test_10_basic_user_cannot_approve_or_force_material_request(self):
        basic_user = self.env['res.users'].create({
            'name': 'Material Request Basic User',
            'login': 'material-request-basic-production-gate',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref(
                    'ff_construction_ultimate.group_construction_user'
                ).id,
            ])],
        })
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', self.company.id),
        ], limit=1)
        product = self.env['product.product'].create({
            'name': 'Approval Guard Material',
            'type': 'consu',
            'is_storable': True,
        })
        request = self.env['construction.material.request'].create({
            'project_id': self.project.id,
            'source_location_id': warehouse.lot_stock_id.id,
            'destination_location_id': self.project.stock_location_id.id,
            'state': 'submitted',
            'line_ids': [Command.create({
                'product_id': product.id,
                'requested_qty': 1,
                'approved_qty': 1,
            })],
        })
        with self.assertRaises(AccessError):
            request.with_user(basic_user).action_approve()
        with self.assertRaises(AccessError):
            request.with_user(basic_user).write({'state': 'approved'})
        with self.assertRaises(AccessError):
            self.env['construction.material.request'].with_user(basic_user).create({
                'project_id': self.project.id,
                'source_location_id': warehouse.lot_stock_id.id,
                'destination_location_id': self.project.stock_location_id.id,
                'state': 'approved',
            })

    def test_11_accountant_cannot_approve_subcontract(self):
        accountant = self.env['res.users'].create({
            'name': 'Subcontract Accountant Guard',
            'login': 'subcontract-accountant-production-gate',
            'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref(
                    'ff_construction_ultimate.group_construction_accountant'
                ).id,
            ])],
        })
        subcontractor = self.env['res.partner'].create({
            'name': 'Subcontract Approval Guard Vendor',
        })
        subcontract = self.env['construction.subcontract'].create({
            'project_id': self.project.id,
            'subcontractor_id': subcontractor.id,
            'line_ids': [Command.create({
                'description': 'Guarded Work',
                'uom_id': self.env.ref('uom.product_uom_unit').id,
                'quantity': 1,
                'unit_price': 100,
            })],
        })
        with self.assertRaises(AccessError):
            subcontract.with_user(accountant).action_approve()
        with self.assertRaises(AccessError):
            subcontract.with_user(accountant).write({'state': 'approved'})
