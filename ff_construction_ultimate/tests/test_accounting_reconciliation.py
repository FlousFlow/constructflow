# -*- coding: utf-8 -*-

from odoo import Command
from odoo.tests import common, tagged


@tagged('post_install', '-at_install', 'constructflow', 'accounting_reconciliation')
class TestAccountingReconciliation(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.expense = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', 'in', ('expense', 'cost_of_revenue')),
        ], limit=1)
        cls.counterpart = cls.env['account.account'].search([
            ('company_ids', 'in', cls.company.id),
            ('account_type', 'in', ('liability_current', 'liability_payable')),
        ], limit=1)
        cls.journal = cls.env['account.journal'].search([
            ('company_id', '=', cls.company.id),
            ('type', '=', 'general'),
        ], limit=1)
        cls.partner = cls.env['res.partner'].create({'name': 'Reconciliation Vendor'})
        cls.project = cls.env['project.project'].create({
            'name': 'Accounting Reconciliation Project',
            'is_construction_project': True,
            'contract_value': 10_000,
        })
        cls.boq = cls.env['construction.boq.line'].create({
            'name': 'Reconciliation BOQ',
            'item_code': 'ACC-REC-001',
            'project_id': cls.project.id,
            'company_id': cls.company.id,
            'quantity_contract': 10,
            'unit_sale_price': 1_000,
            'unit_estimated_cost': 700,
        })

    def _post_cost(self, amount, boq=False):
        debit = max(amount, 0)
        credit = max(-amount, 0)
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': self.journal.id,
            'company_id': self.company.id,
            'line_ids': [
                Command.create({
                    'name': 'Project cost',
                    'account_id': self.expense.id,
                    'debit': debit,
                    'credit': credit,
                    'project_id': self.project.id,
                    'boq_line_id': boq.id if boq else False,
                }),
                Command.create({
                    'name': 'Project cost counterpart',
                    'account_id': self.counterpart.id,
                    'debit': credit,
                    'credit': debit,
                }),
            ],
        })
        move.action_post()
        return move

    def test_unallocated_cost_and_reversal_are_net_not_doubled(self):
        self._post_cost(1_000)
        self._post_cost(-400)
        self.project._compute_project_actual_cost()
        self.assertEqual(self.project.total_unallocated_cost, 600)
        self.assertEqual(self.project.total_project_actual_cost, 600)

    def test_boq_cost_and_reversal_reconcile_categories(self):
        self._post_cost(1_000, self.boq)
        self._post_cost(-250, self.boq)
        self.boq._compute_actual_costs()
        self.assertEqual(self.boq.actual_total_cost, 750)
        self.assertEqual(
            self.boq.actual_total_cost,
            self.boq.actual_material_cost
            + self.boq.actual_subcontractor_cost
            + self.boq.actual_labor_cost
            + self.boq.actual_equipment_cost
            + self.boq.actual_site_expense_cost
            + self.boq.actual_overhead_cost,
        )

    def test_legacy_boq_expense_reduces_open_purchase_commitment(self):
        product = self.env['product.product'].create({
            'name': 'Commitment Test Material',
            'type': 'consu',
            'is_storable': True,
            'standard_price': 100,
        })
        po = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'company_id': self.company.id,
            'order_line': [Command.create({
                'name': product.name,
                'product_id': product.id,
                'product_qty': 10,
                'product_uom_id': product.uom_id.id,
                'price_unit': 100,
                'boq_line_id': self.boq.id,
                'project_id': self.project.id,
            })],
        })
        po.button_confirm()
        self.assertIn(po.state, ('purchase', 'done'))
        self.assertEqual(po.order_line.boq_line_id, self.boq)
        self.assertEqual(po.order_line.price_subtotal, 1_000)
        self.env.flush_all()
        self.boq._compute_committed_costs()
        self.assertEqual(self.boq.committed_purchase_cost, 1_000)
        self._post_cost(400, self.boq)
        self.boq._compute_committed_costs()
        self.assertEqual(self.boq.committed_purchase_cost, 600)

    def test_contract_boq_reconciliation_is_zero_when_complete(self):
        self.project._compute_boq_totals()
        self.project._compute_boq_contract_variance()
        self.assertEqual(self.project.total_boq_contract_amount, 10_000)
        self.assertEqual(self.project.boq_contract_variance, 0)
