# -*- coding: utf-8 -*-

import base64
import io

from openpyxl import Workbook

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import common, tagged


@tagged('post_install', '-at_install', 'constructflow')
class TestBoqImportAndReports(common.TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.analytic = cls.env['account.analytic.account'].create({
            'name': 'Import Test Analytic',
            'plan_id': 1,
            'company_id': cls.company.id,
        })
        cls.project = cls.env['project.project'].create({
            'name': 'BOQ Import Project',
            'is_construction_project': True,
            'analytic_account_id': cls.analytic.id,
        })
        cls.uom = cls.env.ref('uom.product_uom_unit')

    def _workbook(self, headers, rows):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        output = io.BytesIO()
        workbook.save(output)
        workbook.close()
        return base64.b64encode(output.getvalue())

    def _wizard(self, file_data, **extra):
        values = {
            'project_id': self.project.id,
            'company_id': self.company.id,
            'file': file_data,
            'file_name': 'boq.xlsx',
        }
        values.update(extra)
        return self.env['construction.boq.import.wizard'].create(values)

    def test_valid_import_creates_section_line_and_cost_code(self):
        file_data = self._workbook(
            [
                'item_code', 'description', 'uom', 'quantity', 'section',
                'unit_sale_price', 'unit_estimated_cost', 'cost_code',
            ],
            [
                ['SEC-01', 'Foundation', 'Units', 0, 'yes', 0, 0, 'CIVIL'],
                ['ITEM-01', 'Concrete Works', 'Units', 10, '', 500, 300, 'CIVIL'],
            ],
        )
        wizard = self._wizard(file_data, allow_create_cost_codes=True)

        action = wizard.action_import()

        lines = self.env['construction.boq.line'].search([
            ('project_id', '=', self.project.id),
            ('item_code', 'in', ('SEC-01', 'ITEM-01')),
        ])
        self.assertEqual(len(lines), 2)
        section = lines.filtered(lambda line: line.item_code == 'SEC-01')
        item = lines.filtered(lambda line: line.item_code == 'ITEM-01')
        self.assertTrue(section.section)
        self.assertEqual(item.parent_id, section)
        self.assertEqual(item.quantity_contract, 10)
        self.assertEqual(item.total_estimated_cost, 3_000)
        self.assertEqual(item.cost_code_id.code, 'CIVIL')
        self.assertIn('Created: 2', wizard.result_summary)
        self.assertEqual(action['res_id'], wizard.id)

    def test_duplicate_import_skips_then_updates_when_enabled(self):
        headers = ['item_code', 'description', 'uom', 'quantity', 'unit_sale_price']
        first_file = self._workbook(headers, [['DUP-01', 'Original', 'Units', 2, 100]])
        self._wizard(first_file).action_import()

        update_file = self._workbook(headers, [['DUP-01', 'Updated', 'Units', 5, 200]])
        skipped = self._wizard(update_file)
        skipped.action_import()
        line = self.env['construction.boq.line'].search([
            ('project_id', '=', self.project.id), ('item_code', '=', 'DUP-01'),
        ])
        self.assertEqual(line.name, 'Original')
        self.assertIn('Skipped: 1', skipped.result_summary)

        updated = self._wizard(update_file, allow_duplicate_items=True)
        updated.action_import()
        self.assertEqual(line.name, 'Updated')
        self.assertEqual(line.quantity_contract, 5)
        self.assertIn('Updated: 1', updated.result_summary)

    def test_import_rejects_invalid_extension_and_missing_headers(self):
        valid_data = self._workbook(
            ['item_code', 'description', 'uom', 'quantity'],
            [['A', 'Item A', 'Units', 1]],
        )
        invalid_extension = self._wizard(valid_data, file_name='boq.csv')
        with self.assertRaisesRegex(UserError, 'Only .xlsx'):
            invalid_extension.action_import()

        missing_headers = self._wizard(
            self._workbook(['item_code', 'description'], [['A', 'Item A']])
        )
        with self.assertRaisesRegex(UserError, 'Missing required columns'):
            missing_headers.action_import()

    def test_import_rejects_cross_company_project(self):
        other_company = self.env['res.company'].create({'name': 'Import Other Company'})
        wizard = self._wizard(
            self._workbook(
                ['item_code', 'description', 'uom', 'quantity'],
                [['A', 'Item A', 'Units', 1]],
            ),
            company_id=other_company.id,
        )
        with self.assertRaisesRegex(ValidationError, 'project and import company'):
            wizard.action_import()

    def test_report_value_providers_return_expected_models(self):
        boq = self.env['construction.boq.line'].create({
            'name': 'Report BOQ',
            'item_code': 'REPORT-01',
            'project_id': self.project.id,
            'company_id': self.company.id,
            'uom_id': self.uom.id,
            'quantity_contract': 10,
            'unit_estimated_cost': 50,
        })
        report_cases = (
            ('report.ff_construction_ultimate.report_project_cost_summary', [self.project.id], 'project.project'),
            ('report.ff_construction_ultimate.report_overrun_alerts', [self.project.id], 'project.project'),
            ('report.ff_construction_ultimate.report_boq_overrun_lines', [boq.id], 'construction.boq.line'),
            ('report.ff_construction_ultimate.report_materials_issued', [], 'construction.material.issue.line'),
            ('report.ff_construction_ultimate.report_site_custody', [], 'construction.site.custody'),
            ('report.ff_construction_ultimate.report_subcontract_certificate', [], 'construction.subcontract.certificate'),
        )
        for model_name, docids, expected_model in report_cases:
            values = self.env[model_name]._get_report_values(
                docids, data={'as_of': fields.Date.today()}
            )
            self.assertEqual(values['doc_model'], expected_model)
            self.assertEqual(values['doc_ids'], docids)
            self.assertIn('format_date', values)

        grouped = self.env[
            'report.ff_construction_ultimate.report_cost_code_analysis'
        ]._get_report_values([boq.id])
        self.assertEqual(grouped['doc_model'], 'construction.boq.line')
        self.assertEqual(len(grouped['grouped_lines']), 1)
        self.assertEqual(grouped['grouped_lines'][0]['total_estimated'], 500)

        material_report = self.env.ref(
            'ff_construction_ultimate.action_report_materials_issued'
        )
        self.assertEqual(
            material_report.model, 'construction.material.issue.line'
        )

    def test_dashboard_uses_cost_summary_and_duplicate_menu_is_hidden(self):
        action = self.env.ref(
            'ff_construction_ultimate.action_project_cost_summary'
        )
        self.assertEqual(
            action.view_id,
            self.env.ref(
                'ff_construction_ultimate.view_project_cost_summary_tree'
            ),
        )
        self.assertFalse(
            self.env.ref(
                'ff_construction_ultimate.menu_report_cost_summary',
                raise_if_not_found=False,
            ).active
        )
        self.assertFalse(
            self.env.ref(
                'ff_construction_ultimate.menu_constructflow_flow_audits',
                raise_if_not_found=False,
            ).active
        )
