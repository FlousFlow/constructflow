# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

import base64
import io
import os

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class BoqImportWizard(models.TransientModel):
    _name = 'construction.boq.import.wizard'
    _description = 'BOQ Import Wizard'

    project_id = fields.Many2one(
        'project.project', string='Project',
        required=True,
        domain="[('is_construction_project', '=', True)]",
    )
    file = fields.Binary(
        string='Excel File', required=True,
    )
    file_name = fields.Char(
        string='File Name',
    )
    allow_create_cost_codes = fields.Boolean(
        string='Allow Create Cost Codes',
        help='If checked, missing cost codes will be created automatically.',
    )
    allow_duplicate_items = fields.Boolean(
        string='Allow Duplicate Items',
        help='If checked, duplicate item codes will be updated instead of skipped.',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company,
    )
    result_summary = fields.Text(
        string='Import Summary', readonly=True,
    )

    def action_import(self):
        """Import BOQ lines from Excel file."""
        self.ensure_one()
        if not self.file:
            raise UserError(_('Please upload an Excel file.'))
        if self.project_id.company_id != self.company_id:
            raise ValidationError(_('The project and import company must be the same.'))
        extension = os.path.splitext(self.file_name or '')[1].lower()
        if extension not in ('.xlsx', '.xlsm'):
            raise UserError(_('Only .xlsx and .xlsm files are supported.'))

        try:
            import openpyxl
        except ImportError:
            raise UserError(
                _('openpyxl is required. Install it with: pip install openpyxl')
            )

        file_data = base64.b64decode(self.file)
        if len(file_data) > 10 * 1024 * 1024:
            raise UserError(_('The Excel file cannot exceed 10 MB.'))
        workbook = openpyxl.load_workbook(
            io.BytesIO(file_data), read_only=True, data_only=True,
        )
        sheet = workbook.active
        if sheet.max_row > 10001:
            workbook.close()
            raise UserError(_('The import is limited to 10,000 data rows per file.'))

        # Read headers
        headers = {}
        for col_idx, cell in enumerate(sheet[1], start=1):
            if cell.value:
                headers[cell.value.strip().lower()] = col_idx

        required = ['item_code', 'description', 'uom', 'quantity']
        missing = [h for h in required if h not in headers]
        if missing:
            raise UserError(
                _('Missing required columns: %s', ', '.join(missing))
            )

        created = 0
        updated = 0
        skipped = 0
        errors = []

        current_section = None
        section_sequence = 0

        for row_idx in range(2, sheet.max_row + 1):
            row_data = {}
            for header, col_idx in headers.items():
                cell = sheet.cell(row=row_idx, column=col_idx)
                row_data[header] = cell.value

            item_code = row_data.get('item_code', '')
            description = row_data.get('description', '')
            if not item_code or not description:
                if not item_code and not description:
                    continue
                skipped += 1
                continue

            # Determine if this is a section
            is_section = row_data.get('section', '')
            if is_section:
                is_section = str(is_section).strip().lower() in ('yes', 'true', '1', 'y', 'section')
            else:
                is_section = False
                
            uom_name = row_data.get('uom', 'Unit(s)')

            try:
                # Find or create UOM
                uom = self.env['uom.uom'].search([
                    ('name', '=', str(uom_name).strip())
                ], limit=1)
                if not uom:
                    uom = self.env['uom.uom'].search([
                        ('name', 'ilike', str(uom_name).strip())
                    ], limit=1)
                if not uom:
                    uom = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
                    if not uom:
                        uom = self.env['uom.uom'].search([], limit=1)

                # Find or create cost code
                cost_code = None
                cost_code_name = row_data.get('cost_code', '')
                if cost_code_name:
                    cost_code = self.env['construction.cost.code'].search([
                        ('code', 'ilike', str(cost_code_name)),
                        ('company_id', '=', self.company_id.id),
                    ], limit=1)
                    if not cost_code:
                        cost_code = self.env['construction.cost.code'].search([
                            ('name', 'ilike', str(cost_code_name)),
                            ('company_id', '=', self.company_id.id),
                        ], limit=1)
                    if not cost_code and self.allow_create_cost_codes:
                        cost_code = self.env['construction.cost.code'].create({
                            'name': str(cost_code_name),
                            'code': str(cost_code_name)[:20],
                            'cost_type': 'material',
                            'company_id': self.company_id.id,
                        })

                quantity = float(row_data.get('quantity', 0) or 0)
                unit_sale_price = float(row_data.get('unit_sale_price', 0) or 0)
                unit_estimated_cost = float(row_data.get('unit_estimated_cost', 0) or 0)

                vals = {
                    'project_id': self.project_id.id,
                    'company_id': self.company_id.id,
                    'item_code': str(item_code),
                    'name': str(description),
                    'section': is_section,
                    'uom_id': uom.id if uom else False,
                    'quantity_contract': quantity,
                    'unit_sale_price': unit_sale_price,
                    'unit_estimated_cost': unit_estimated_cost,
                    'cost_code_id': cost_code.id if cost_code else False,
                    'state': 'draft',
                }

                if is_section:
                    current_section = None
                    section_sequence += 1
                    vals['sequence'] = section_sequence * 10

                existing = self.env['construction.boq.line'].search([
                    ('item_code', '=', str(item_code)),
                    ('project_id', '=', self.project_id.id),
                    ('company_id', '=', self.company_id.id),
                ], limit=1)

                if existing:
                    if self.allow_duplicate_items:
                        existing.write(vals)
                        updated += 1
                    else:
                        skipped += 1
                else:
                    if current_section and not is_section:
                        vals['parent_id'] = current_section.id
                    line = self.env['construction.boq.line'].create(vals)
                    if is_section:
                        current_section = line
                    created += 1

            except Exception as e:
                errors.append(_('Row %(row)s: %(error)s', row=row_idx, error=str(e)))
                skipped += 1

        workbook.close()

        summary_parts = [
            _('Created: %(count)s', count=created),
            _('Updated: %(count)s', count=updated),
            _('Skipped: %(count)s', count=skipped),
        ]
        if errors:
            summary_parts.append(_('Errors: %(count)s', count=len(errors)))
            summary_parts.extend(errors[:10])

        self.result_summary = '\n'.join(summary_parts)

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'construction.boq.import.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'name': _('BOQ Import Results'),
        }
