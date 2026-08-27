# -*- coding: utf-8 -*-

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import common, tagged


@tagged('post_install', '-at_install', 'constructflow', 'full_project')
class TestFullConstructionProjectFlow(common.TransactionCase):
    """One connected project exercising every material operational branch."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.client = cls.env['res.partner'].create({'name': 'E2E Project Owner'})
        cls.subcontractor = cls.env['res.partner'].create({'name': 'E2E Subcontractor'})
        cls.custodian = cls.env['res.partner'].create({'name': 'E2E Site Engineer'})
        cls.uom = cls.env.ref('uom.product_uom_unit')
        cls.warehouse = cls.env['stock.warehouse'].search([
            ('company_id', '=', cls.company.id),
        ], limit=1)
        cls.bank_journal = cls.env['account.journal'].search([
            ('company_id', '=', cls.company.id),
            ('type', 'in', ('bank', 'cash')),
        ], limit=1)
        cls.asset_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', '=', 'asset_current'),
        ], limit=1)
        cls.liability_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', '=', 'liability_current'),
        ], limit=1)
        cls.expense_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', 'in', ('expense', 'cost_of_revenue')),
        ], limit=1)
        cls.income_account = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', '=', 'income'),
        ], limit=1)
        cls.company.write({
            'construction_progress_income_account_id': cls.income_account.id,
            'construction_subcontract_expense_account_id': cls.expense_account.id,
            'construction_project_expense_account_id': cls.expense_account.id,
            'construction_client_retention_account_id': cls.asset_account.id,
            'construction_client_deduction_account_id': cls.asset_account.id,
            'construction_client_advance_account_id': cls.liability_account.id,
            'construction_subcontract_retention_account_id': cls.liability_account.id,
            'construction_subcontract_advance_account_id': cls.asset_account.id,
            'custody_advance_account_id': cls.asset_account.id,
            'custody_payment_journal_id': cls.bank_journal.id,
        })
        cls.analytic = cls.env['account.analytic.account'].create({
            'name': 'E2E Construction Project',
            'plan_id': 1,
            'company_id': cls.company.id,
        })
        cls.project = cls.env['project.project'].create({
            'name': 'E2E Complete Construction Project',
            'is_construction_project': True,
            'analytic_account_id': cls.analytic.id,
            'client_id': cls.client.id,
            'contract_value': 1_000_000,
            'retention_rate': 5,
            'advance_payment_rate': 10,
            'planned_start_date': fields.Date.today(),
            'planned_end_date': fields.Date.today() + timedelta(days=180),
            'budget_control_policy': 'warning_only',
        })
        cls.site_location = cls.env['stock.location'].create({
            'name': 'E2E Site Store',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'company_id': cls.company.id,
        })
        cls.site = cls.env['construction.site'].create({
            'name': 'Main Site',
            'project_id': cls.project.id,
            'location_id': cls.site_location.id,
            'company_id': cls.company.id,
        })
        cls.material_cc = cls.env['construction.cost.code'].create({
            'name': 'E2E Materials', 'code': 'E2E-MAT', 'cost_type': 'material',
            'default_account_id': cls.expense_account.id,
            'company_id': cls.company.id,
        })
        cls.service_cc = cls.env['construction.cost.code'].create({
            'name': 'E2E Subcontract', 'code': 'E2E-SUB', 'cost_type': 'subcontractor',
            'default_account_id': cls.expense_account.id,
            'company_id': cls.company.id,
        })
        cls.site_cc = cls.env['construction.cost.code'].create({
            'name': 'E2E Site Expense', 'code': 'E2E-SITE', 'cost_type': 'site_expense',
            'default_account_id': cls.expense_account.id,
            'company_id': cls.company.id,
        })
        cls.stock_product = cls.env['product.product'].create({
            'name': 'E2E Cement', 'type': 'consu', 'is_storable': True,
            'uom_id': cls.uom.id, 'standard_price': 100,
            'supplier_taxes_id': [Command.clear()],
        })
        cls.service_product = cls.env['product.product'].create({
            'name': 'E2E Installation', 'type': 'service',
            'uom_id': cls.uom.id, 'supplier_taxes_id': [Command.clear()],
        })
        cls.env['stock.quant']._update_available_quantity(
            cls.stock_product, cls.warehouse.lot_stock_id, 100,
        )

    def _validate_picking(self, picking):
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            if 'picked' in move._fields:
                move.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def _post_project_cost(self, amount, boq_line=False, cost_code=False):
        """Post a deterministic project cost or reversal for stress testing."""
        general_journal = self.env['account.journal'].search([
            ('company_id', '=', self.company.id),
            ('type', '=', 'general'),
        ], limit=1)
        debit = max(amount, 0)
        credit = max(-amount, 0)
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': general_journal.id,
            'company_id': self.company.id,
            'line_ids': [
                Command.create({
                    'name': 'E2E stress project cost',
                    'account_id': self.expense_account.id,
                    'debit': debit,
                    'credit': credit,
                    'project_id': self.project.id,
                    'boq_line_id': boq_line.id if boq_line else False,
                    'cost_code_id': cost_code.id if cost_code else False,
                }),
                Command.create({
                    'name': 'E2E stress project cost counterpart',
                    'account_id': self.liability_account.id,
                    'debit': credit,
                    'credit': debit,
                }),
            ],
        })
        move.action_post()
        return move

    def test_hard_project_financial_stress_reconciliation(self):
        """Reconcile a difficult project from contract through forecast and P&L."""
        self.project.action_activate()
        contract = self.env['construction.contract'].create({
            'project_id': self.project.id,
            'partner_id': self.client.id,
            'contract_value': 1_000_000,
            'retention_percent': 5,
        })
        contract.action_confirm()
        contract.action_activate()

        material_boq = self.env['construction.boq.line'].create({
            'name': 'Stress Structural Materials',
            'item_code': 'E2E-STRESS-MAT',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'product_id': self.stock_product.id,
            'product_type': 'consu',
            'is_storable': True,
            'uom_id': self.uom.id,
            'quantity_contract': 100,
            'unit_sale_price': 4_000,
            'unit_estimated_cost': 2_400,
            'cost_code_id': self.material_cc.id,
        })
        service_boq = self.env['construction.boq.line'].create({
            'name': 'Stress Installation Works',
            'item_code': 'E2E-STRESS-SRV',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'product_id': self.service_product.id,
            'product_type': 'service',
            'is_storable': False,
            'uom_id': self.uom.id,
            'quantity_contract': 100,
            'unit_sale_price': 6_000,
            'unit_estimated_cost': 3_600,
            'cost_code_id': self.service_cc.id,
        })
        (material_boq | service_boq).action_approve()
        (material_boq | service_boq).action_lock()

        purchase = self.env['purchase.order'].create({
            'partner_id': self.subcontractor.id,
            'company_id': self.company.id,
            'order_line': [Command.create({
                'name': 'Stress material commitment',
                'product_id': self.stock_product.id,
                'product_qty': 100,
                'product_uom_id': self.uom.id,
                'price_unit': 2_000,
                'project_id': self.project.id,
                'boq_line_id': material_boq.id,
            })],
        })
        purchase.button_confirm()

        direct_subcontract = self.env['construction.subcontract'].create({
            'project_id': self.project.id,
            'subcontractor_id': self.subcontractor.id,
            'start_date': fields.Date.today(),
            'line_ids': [Command.create({
                'description': 'Specialist installation commitment',
                'boq_line_id': service_boq.id,
                'uom_id': self.uom.id,
                'quantity': 20,
                'unit_price': 5_000,
                'cost_code_id': self.service_cc.id,
            })],
        })
        direct_subcontract.action_approve()
        direct_subcontract.action_activate()

        # Actual costs include corrections and costs not allocated to a BOQ.
        self._post_project_cost(80_000, material_boq, self.material_cc)
        self._post_project_cost(-20_000, material_boq, self.material_cc)
        self._post_project_cost(300_000, service_boq, self.service_cc)
        self._post_project_cost(40_000)
        self._post_project_cost(-10_000)

        certificate = self.env['construction.certificate'].create({
            'project_id': self.project.id,
            'contract_id': contract.id,
            'current_certified': 420_000,
            'other_deductions': 5_000,
            'line_ids': [
                Command.create({
                    'description': '30% structural materials',
                    'boq_line_id': material_boq.id,
                    'current_qty': 30,
                    'unit_price': 4_000,
                }),
                Command.create({
                    'description': '50% installation works',
                    'boq_line_id': service_boq.id,
                    'current_qty': 50,
                    'unit_price': 6_000,
                }),
            ],
        })
        certificate.action_submit()
        self.env['ir.attachment'].create({
            'name': 'stress-signed-certificate.pdf',
            'raw': b'signed stress scenario evidence',
            'res_model': certificate._name,
            'res_id': certificate.id,
        })
        certificate.action_approve()
        certificate.action_create_invoice()
        certificate.invoice_id.action_post()

        self.env.flush_all()
        (material_boq | service_boq)._compute_actual_costs()
        (material_boq | service_boq)._compute_committed_costs()
        (material_boq | service_boq)._compute_budget_analysis()
        (material_boq | service_boq)._compute_revenue()
        (material_boq | service_boq)._compute_progress_percent()
        (material_boq | service_boq)._compute_poc_revenue()
        self.project._compute_boq_totals()
        self.project._compute_boq_contract_variance()
        self.project._compute_project_actual_cost()
        self.project._compute_completion_percent()
        self.project._compute_poc_revenue_totals()
        self.project._compute_project_pnl()
        self.project._compute_forecast()
        self.project._compute_boq_alerts()

        self.assertEqual(self.project.total_boq_contract_amount, 1_000_000)
        self.assertEqual(self.project.boq_contract_variance, 0)
        self.assertEqual(material_boq.actual_total_cost, 60_000)
        self.assertEqual(material_boq.committed_purchase_cost, 140_000)
        self.assertEqual(service_boq.actual_total_cost, 300_000)
        self.assertEqual(service_boq.committed_subcontractor_cost, 100_000)
        self.assertEqual(service_boq.remaining_budget, -40_000)
        self.assertEqual(self.project.total_unallocated_cost, 30_000)
        self.assertEqual(self.project.total_project_actual_cost, 390_000)
        self.assertEqual(self.project.total_boq_committed_cost, 240_000)
        self.assertEqual(self.project.total_poc_earned_revenue, 420_000)
        self.assertEqual(self.project.actual_profit_loss, 30_000)
        self.assertAlmostEqual(self.project.completion_percent, 0.42, places=2)
        self.assertEqual(self.project.forecast_final_cost, 630_000)
        self.assertEqual(self.project.expected_final_margin, 370_000)
        self.assertEqual(self.project.boq_lines_over_budget_count, 1)
        self.assertEqual(certificate.invoice_id.state, 'posted')

    def test_project_scope_guards_reject_cross_project_links(self):
        other_project = self.env['project.project'].create({
            'name': 'E2E Other Scope Project',
            'is_construction_project': True,
            'company_id': self.company.id,
        })
        other_site = self.env['construction.site'].create({
            'name': 'E2E Other Scope Site',
            'project_id': other_project.id,
            'company_id': self.company.id,
        })
        with self.assertRaises(ValidationError):
            self.env['construction.material.request'].create({
                'project_id': self.project.id,
                'site_id': other_site.id,
                'source_location_id': self.warehouse.lot_stock_id.id,
                'destination_location_id': self.site_location.id,
            })

        other_boq = self.env['construction.boq.line'].create({
            'name': 'Other Project BOQ',
            'item_code': 'E2E-OTHER-SCOPE',
            'project_id': other_project.id,
            'company_id': self.company.id,
            'product_id': self.service_product.id,
            'product_type': 'service',
            'uom_id': self.uom.id,
            'quantity_contract': 1,
            'unit_sale_price': 100,
            'unit_estimated_cost': 50,
            'cost_code_id': self.service_cc.id,
        })
        with self.assertRaises(ValidationError):
            self.env['construction.subcontract'].create({
                'project_id': self.project.id,
                'subcontractor_id': self.subcontractor.id,
                'line_ids': [Command.create({
                    'description': 'Cross-project line',
                    'boq_line_id': other_boq.id,
                    'uom_id': self.uom.id,
                    'quantity': 1,
                    'unit_price': 50,
                    'cost_code_id': self.service_cc.id,
                })],
            })

    def test_complete_project_lifecycle(self):
        self.project.action_activate()
        self.assertEqual(self.project.construction_state, 'active')

        contract = self.env['construction.contract'].create({
            'project_id': self.project.id, 'partner_id': self.client.id,
            'contract_value': 1_000_000, 'retention_percent': 5,
            'advance_percent': 10,
        })
        contract.action_confirm()
        contract.action_activate()
        variation = self.env['construction.contract.variation.order'].create({
            'contract_id': contract.id, 'vo_type': 'addition', 'amount': 50_000,
            'reason': 'Additional foundation works',
        })
        variation.action_submit()
        variation.action_approve()
        variation.action_apply()
        self.assertEqual(contract.revised_contract_value, 1_050_000)

        stock_boq = self.env['construction.boq.line'].create({
            'name': 'Cement Supply', 'item_code': 'E2E-BOQ-MAT',
            'project_id': self.project.id, 'company_id': self.company.id,
            'product_id': self.stock_product.id, 'product_type': 'consu',
            'is_storable': True, 'uom_id': self.uom.id,
            'quantity_contract': 100, 'unit_sale_price': 300,
            'unit_estimated_cost': 100, 'cost_code_id': self.material_cc.id,
        })
        service_boq = self.env['construction.boq.line'].create({
            'name': 'Installation Works', 'item_code': 'E2E-BOQ-SRV',
            'project_id': self.project.id, 'company_id': self.company.id,
            'product_id': self.service_product.id, 'product_type': 'service',
            'is_storable': False, 'uom_id': self.uom.id,
            'quantity_contract': 100, 'unit_sale_price': 500,
            'unit_estimated_cost': 300, 'cost_code_id': self.service_cc.id,
        })
        (stock_boq | service_boq).action_approve()
        (stock_boq | service_boq).action_lock()
        self.assertEqual(stock_boq.billing_route, 'purchase_stock')
        self.assertEqual(service_boq.billing_route, 'direct_service')

        material_request = self.env['construction.material.request'].create({
            'project_id': self.project.id, 'site_id': self.site.id,
            'source_location_id': self.warehouse.lot_stock_id.id,
            'destination_location_id': self.site_location.id,
            'line_ids': [Command.create({
                'product_id': self.stock_product.id, 'requested_qty': 20,
                'approved_qty': 20, 'estimated_unit_cost': 100,
                'boq_line_id': stock_boq.id, 'cost_code_id': self.material_cc.id,
            })],
        })
        material_request.action_submit()
        material_request.action_approve()
        material_request.action_create_stock_transfer()
        picking_action = material_request.action_view_pickings()
        self.assertIn(material_request.picking_ids.id, picking_action['domain'][0][2])
        self._validate_picking(material_request.picking_ids)
        # Validating the picking auto-issues the request via the
        # StockMove._action_done hook — no explicit call needed.
        self.assertEqual(material_request.state, 'issued')

        material_issue = self.env['construction.material.issue'].create({
            'site_id': self.site.id,
            'line_ids': [Command.create({
                'product_id': self.stock_product.id, 'quantity': 5,
                'unit_cost': 100, 'boq_line_id': stock_boq.id,
                'cost_code_id': self.material_cc.id,
            })],
        })
        material_issue.action_confirm()
        issue_picking_action = material_issue.action_view_picking()
        self.assertEqual(issue_picking_action['res_id'], material_issue.picking_id.id)
        self._validate_picking(material_issue.picking_id)
        self.assertEqual(material_issue.state, 'done')
        self.assertEqual(material_issue.picking_id.state, 'done')
        self.assertFalse(self.env['account.move'].search([
            ('ref', '=', material_issue.name),
        ]), 'Material issue must not create a duplicate manual journal entry.')

        advance = self.env['construction.advance'].create({
            'project_id': self.project.id, 'amount': 100_000,
            'recovery_percent': 10, 'journal_id': self.bank_journal.id,
        })
        advance.action_approve()
        advance.action_receive()
        # A posted Odoo 19 payment remains ``in_process`` until its bank
        # outstanding line is reconciled. Journals configured for immediate
        # settlement may report ``paid`` directly; both represent a valid
        # posted advance at this point in the construction flow.
        self.assertIn(advance.payment_id.state, ('in_process', 'paid'))
        self.assertEqual(advance.payment_id.move_id.state, 'posted')

        custody = self.env['construction.site.custody'].create({
            'project_id': self.project.id, 'site_id': self.site.id,
            'partner_id': self.custodian.id, 'requested_amount': 9_000,
            'date_due': fields.Date.today() + timedelta(days=7),
        })
        custody.action_submit()
        custody.action_approve()
        custody.action_register_payment()
        attachment_action = custody.action_view_attachments()
        self.assertEqual(attachment_action['res_model'], 'ir.attachment')
        labor = self.env['construction.labor'].create({
            'project_id': self.project.id, 'site_id': self.site.id,
            'trade': 'laborer', 'worker_count': 5, 'hours': 8,
            'rate_per_hour': 100, 'custody_id': custody.id,
            'boq_line_id': service_boq.id, 'cost_code_id': self.site_cc.id,
        })
        equipment = self.env['construction.equipment'].create({
            'name': 'E2E Excavator', 'project_id': self.project.id,
            'site_id': self.site.id, 'equipment_type': 'rented',
            'hours_used': 5, 'daily_rate': 1_000, 'custody_id': custody.id,
            'boq_line_id': service_boq.id, 'cost_code_id': self.site_cc.id,
        })
        labor.action_submit()
        labor.action_approve_and_settle()
        equipment.action_submit()
        equipment.action_approve_and_settle()
        custody.action_submit_settlement()
        custody.action_approve_settlement()
        self.assertEqual(custody.state, 'settled')
        self.assertEqual(labor.state, 'settled')
        self.assertEqual(equipment.state, 'settled')
        self.assertTrue(custody.line_ids.mapped('settlement_move_id'))

        subcontract = self.env['construction.subcontract'].create({
            'project_id': self.project.id, 'subcontractor_id': self.subcontractor.id,
            'start_date': fields.Date.today(), 'retention_rate': 5,
            'advance_payment_rate': 10, 'advance_payment_amount': 5_000,
            'line_ids': [
                Command.create({
                    'description': stock_boq.name, 'boq_line_id': stock_boq.id,
                    'uom_id': self.uom.id, 'quantity': 20, 'unit_price': 100,
                    'cost_code_id': self.material_cc.id,
                }),
                Command.create({
                    'description': service_boq.name, 'boq_line_id': service_boq.id,
                    'uom_id': self.uom.id, 'quantity': 10, 'unit_price': 300,
                    'cost_code_id': self.service_cc.id,
                }),
            ],
        })
        subcontract.action_approve()
        subcontract.action_activate()
        certificate_action = subcontract.action_view_certificates()
        self.assertEqual(certificate_action['domain'], [('subcontract_id', '=', subcontract.id)])
        sub_cert = self.env['construction.subcontract.certificate'].create({
            'subcontract_id': subcontract.id,
            'line_ids': [
                Command.create({'subcontract_line_id': subcontract.line_ids[0].id, 'current_qty': 5}),
                Command.create({'subcontract_line_id': subcontract.line_ids[1].id, 'current_qty': 2}),
            ],
        })
        self.env['ir.attachment'].create({
            'name': 'signed-subcontract-certificate.pdf', 'raw': b'signed',
            'res_model': sub_cert._name, 'res_id': sub_cert.id,
        })
        sub_cert.action_submit()
        sub_cert.action_engineer_approve()
        sub_cert.action_accountant_review()
        sub_cert.action_approve()
        sub_cert.action_create_purchase_order()
        self.assertEqual(
            sub_cert.action_view_purchase_order()['res_id'],
            sub_cert.purchase_order_id.id,
        )
        sub_cert.purchase_order_id.button_confirm()
        for picking in sub_cert.purchase_order_id.picking_ids:
            self._validate_picking(picking)
        sub_cert.action_create_vendor_bill()
        self.assertEqual(
            sub_cert.action_view_vendor_bill()['res_id'],
            sub_cert.vendor_bill_id.id,
        )
        self.assertEqual(sub_cert.vendor_bill_id.amount_total, sub_cert.net_amount)
        sub_cert.vendor_bill_id.action_post()
        self.assertEqual(sub_cert.vendor_bill_id.state, 'posted')

        client_cert = self.env['construction.certificate'].create({
            'project_id': self.project.id, 'contract_id': contract.id,
            'advance_id': advance.id,
            'current_certified': 50_000, 'advance_recovery': 5_000,
            'other_deductions': 1_000,
            'line_ids': [Command.create({
                'description': 'Certified installation works',
                'boq_line_id': service_boq.id, 'current_qty': 100,
                'unit_price': 500,
            })],
        })
        client_cert.action_submit()
        self.env['ir.attachment'].create({
            'name': 'signed-client-certificate.pdf', 'raw': b'signed',
            'res_model': client_cert._name, 'res_id': client_cert.id,
        })
        client_cert.action_approve()
        client_cert.action_create_invoice()
        client_cert.invoice_id.action_post()
        self.assertEqual(client_cert.invoice_id.state, 'posted')
        self.assertEqual(client_cert.invoice_id.amount_total, client_cert.net_amount)
        self.assertEqual(advance.state, 'partially_recovered')
        retention = self.env['construction.retention'].search([
            ('certificate_id', '=', client_cert.id),
        ], limit=1)
        self.assertTrue(retention)
        retention.release_date = fields.Date.today()
        retention.action_release()
        self.assertEqual(retention.release_invoice_id.amount_total, retention.amount)

        guarantee = self.env['construction.guarantee.check'].create({
            'project_id': self.project.id, 'bank_name': 'E2E Bank',
            'amount': 25_000, 'date_issue': fields.Date.today(),
            'date_expiry': fields.Date.today() + timedelta(days=30),
        })
        guarantee.action_activate()
        guarantee.action_return()
        self.assertEqual(guarantee.state, 'returned')

        audit = self.env['construction.flow.auditor'].create({
            'project_id': self.project.id,
        })
        audit.action_recompute()
        self.assertIn(audit.overall_risk_level, ('green', 'yellow', 'red'))
        self.assertGreaterEqual(audit.overall_risk_score, 0)
        self.assertLessEqual(audit.overall_risk_score, 100)

        stock_boq.action_refresh_costs()
        self.assertGreaterEqual(stock_boq.actual_total_cost, 0)
        analytic_action = self.client.action_view_all_analytic_accounts()
        self.assertIn(self.analytic.id, analytic_action['domain'][0][2])
        analytic_items_action = self.client.action_open_analytic_items()
        self.assertIn(self.analytic.id, analytic_items_action['domain'][0][2])

    def test_project_reverse_workflow_and_navigation_actions(self):
        self.project.action_activate()
        self.project.action_suspend()
        self.assertEqual(self.project.construction_state, 'suspended')
        self.project.action_resume()
        self.assertEqual(self.project.construction_state, 'active')
        self.project.action_complete()
        self.assertEqual(self.project.construction_state, 'completed')

        for action in (
            self.project.action_view_boq(),
            self.project.action_open_material_requests(),
            self.project.action_open_custodies(),
            self.project.action_open_subcontracts(),
            self.project.action_open_material_issues(),
        ):
            self.assertEqual(action['type'], 'ir.actions.act_window')

        self.project.action_reset_to_draft()
        self.assertEqual(self.project.construction_state, 'draft')
        self.project.action_activate()
        self.project.action_complete()
        self.project.action_close()
        with self.assertRaises(ValidationError):
            self.project.action_reset_to_draft()

    def test_contract_and_client_variation_reverse_workflows(self):
        contract = self.env['construction.contract'].create({
            'project_id': self.project.id,
            'partner_id': self.client.id,
            'contract_value': 100_000,
        })
        contract.action_confirm()
        contract.action_activate()
        contract.action_terminate()
        contract.action_reset_to_draft()
        self.assertEqual(contract.state, 'draft')
        contract.action_confirm()
        contract.action_cancel()
        contract.action_reset_to_draft()

        variation = self.env['construction.contract.variation.order'].create({
            'contract_id': contract.id,
            'vo_type': 'addition',
            'amount': 5_000,
            'reason': 'Rejected scope change',
        })
        variation.action_submit()
        variation.action_reject()
        variation.action_reset_to_draft()
        self.assertEqual(variation.state, 'draft')
        variation.action_cancel()
        self.assertEqual(variation.state, 'cancelled')

        contract.action_confirm()
        contract.action_complete()
        with self.assertRaises(UserError):
            contract.action_cancel()

    def test_material_request_rejection_and_cancellation(self):
        def create_request():
            return self.env['construction.material.request'].create({
                'project_id': self.project.id,
                'site_id': self.site.id,
                'source_location_id': self.warehouse.lot_stock_id.id,
                'destination_location_id': self.site_location.id,
                'line_ids': [Command.create({
                    'product_id': self.stock_product.id,
                    'requested_qty': 2,
                    'approved_qty': 2,
                    'estimated_unit_cost': 100,
                    'cost_code_id': self.material_cc.id,
                })],
            })

        rejected = create_request()
        rejected.action_submit()
        rejected.action_reject()
        self.assertEqual(rejected.state, 'rejected')
        with self.assertRaises(UserError):
            rejected.action_cancel()

        cancelled = create_request()
        cancelled.action_cancel()
        self.assertEqual(cancelled.state, 'cancelled')

    def test_guarantee_expiry_cancel_reset_and_cash(self):
        guarantee = self.env['construction.guarantee.check'].create({
            'project_id': self.project.id,
            'bank_name': 'Workflow Test Bank',
            'amount': 10_000,
            'date_issue': fields.Date.today() - timedelta(days=30),
            'date_expiry': fields.Date.today() - timedelta(days=1),
        })
        guarantee.action_activate()
        guarantee.action_expire()
        self.assertEqual(guarantee.state, 'expired')
        guarantee.action_reset_to_draft()
        guarantee.action_activate()
        guarantee.action_cancel()
        guarantee.action_reset_to_draft()
        guarantee.action_activate()
        guarantee.action_cash()
        self.assertEqual(guarantee.state, 'cashed')
        with self.assertRaises(UserError):
            guarantee.action_cancel()

        cron_guarantee = self.env['construction.guarantee.check'].create({
            'project_id': self.project.id,
            'bank_name': 'Cron Test Bank',
            'amount': 5_000,
            'date_issue': fields.Date.today() - timedelta(days=10),
            'date_expiry': fields.Date.today() - timedelta(days=1),
        })
        cron_guarantee.action_activate()
        self.env['construction.guarantee.check'].cron_expire_guarantees()
        self.assertEqual(cron_guarantee.state, 'expired')

    def test_labor_and_equipment_cancel_reset_workflows(self):
        labor = self.env['construction.labor'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'trade': 'laborer',
            'worker_count': 2,
            'hours': 8,
            'rate_per_hour': 100,
        })
        labor.action_submit()
        labor.action_cancel()
        self.assertEqual(labor.state, 'cancelled')
        labor.action_draft()
        self.assertEqual(labor.state, 'draft')

        equipment = self.env['construction.equipment'].create({
            'name': 'Resettable Equipment',
            'project_id': self.project.id,
            'site_id': self.site.id,
            'equipment_type': 'owned',
            'hours_used': 4,
            'daily_rate': 250,
        })
        equipment.action_submit()
        equipment.action_cancel()
        self.assertEqual(equipment.state, 'cancelled')
        equipment.action_draft()
        self.assertEqual(equipment.state, 'draft')

    def test_custody_confirm_payment_and_overdue_cron(self):
        custody = self.env['construction.site.custody'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'partner_id': self.custodian.id,
            'requested_amount': 1_000,
            'date_due': fields.Date.today() - timedelta(days=1),
        })
        custody.action_submit()
        custody.action_approve()
        custody.action_register_payment()
        custody.state = 'approved'
        custody.action_confirm_payment()
        self.assertEqual(custody.state, 'paid')

        overdue = self.env['construction.site.custody'].create({
            'project_id': self.project.id,
            'site_id': self.site.id,
            'partner_id': self.custodian.id,
            'requested_amount': 500,
            'date_due': fields.Date.today() - timedelta(days=1),
        })
        overdue.action_submit()
        overdue.action_approve()
        overdue.action_register_payment()
        self.env['construction.site.custody'].cron_check_overdue()
        self.assertEqual(overdue.state, 'overdue')

    def test_advance_and_retention_cron_notifications(self):
        advance = self.env['construction.advance'].create({
            'project_id': self.project.id,
            'amount': 10_000,
            'recovery_percent': 10,
            'journal_id': self.bank_journal.id,
        })
        advance.action_approve()
        self.project.completion_percent = 90
        advance_messages = len(advance.message_ids)
        self.env['construction.advance'].cron_check_advance_recovery()
        self.assertGreater(len(advance.message_ids), advance_messages)

        retention = self.env['construction.retention'].create({
            'project_id': self.project.id,
            'amount': 1_000,
            'release_date': fields.Date.today(),
        })
        retention_messages = len(retention.message_ids)
        self.env['construction.retention'].cron_check_release_due()
        self.assertGreater(len(retention.message_ids), retention_messages)

    def test_internal_transfer_pair_sync_draft_cancel_and_unlink(self):
        self.company.transfer_account_id = self.asset_account
        destination_journal = self.env['account.journal'].create({
            'name': 'E2E Destination Bank',
            'code': 'E2EB',
            'type': 'bank',
            'company_id': self.company.id,
            'default_account_id': self.asset_account.id,
        })
        journal_action = self.bank_journal.create_internal_transfer()
        self.assertEqual(journal_action['res_model'], 'account.payment')

        payment = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'amount': 2_000,
            'date': fields.Date.today(),
            'journal_id': self.bank_journal.id,
            'destination_journal_id': destination_journal.id,
            'is_internal_transfer': True,
            'memo': 'E2E paired transfer',
        })
        payment.action_post()
        paired = payment.paired_internal_transfer_payment_id
        self.assertTrue(paired)
        self.assertEqual(paired.paired_internal_transfer_payment_id, payment)
        self.assertEqual(paired.amount, payment.amount)

        payment.action_draft()
        self.assertEqual(payment.state, 'draft')
        self.assertEqual(paired.state, 'draft')
        payment.write({'memo': 'Updated paired transfer'})
        self.assertEqual(paired.memo, 'Updated paired transfer')
        # The savepoint must be the inner context so it sees the exception and
        # rolls back both halves before assertRaises consumes it.
        with self.assertRaisesRegex(UserError, 'cannot change the amount'), \
                self.env.cr.savepoint():
            payment.write({'amount': 2_500})
        self.assertEqual(payment.amount, 2_000)
        self.assertEqual(paired.amount, 2_000)

        paired_id = paired.id
        payment.unlink()
        self.assertFalse(self.env['account.payment'].browse(paired_id).exists())

        cancelled = self.env['account.payment'].create({
            'payment_type': 'outbound',
            'amount': 500,
            'date': fields.Date.today(),
            'journal_id': self.bank_journal.id,
            'destination_journal_id': destination_journal.id,
            'is_internal_transfer': True,
        })
        cancelled.action_post()
        cancelled_pair = cancelled.paired_internal_transfer_payment_id
        cancelled.action_cancel()
        self.assertEqual(cancelled.state, 'canceled')
        self.assertEqual(cancelled_pair.state, 'canceled')
