# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, models, _
from odoo.tools import format_date


class ReportProjectCostSummary(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_project_cost_summary'
    _description = 'Project Cost Summary PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['project.project'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        return {
            'doc_ids': docids, 'doc_model': 'project.project',
            'docs': docs, 'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }


class ReportOverrunAlerts(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_overrun_alerts'
    _description = 'Overrun Alerts PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['project.project'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        return {
            'doc_ids': docids, 'doc_model': 'project.project',
            'docs': docs, 'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }


class ReportBoqOverrunLines(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_boq_overrun_lines'
    _description = 'BOQ Overrun Lines PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['construction.boq.line'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        return {
            'doc_ids': docids, 'doc_model': 'construction.boq.line',
            'docs': docs, 'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }


class ReportMaterialsIssued(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_materials_issued'
    _description = 'Materials Issued PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['construction.material.issue.line'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        return {
            'doc_ids': docids, 'doc_model': 'construction.material.issue.line',
            'docs': docs, 'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }


class ReportSiteCustody(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_site_custody'
    _description = 'Site Custody PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['construction.site.custody'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        return {
            'doc_ids': docids, 'doc_model': 'construction.site.custody',
            'docs': docs, 'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }


class ReportSubcontractCertificate(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_subcontract_certificate'
    _description = 'Subcontract Certificate PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['construction.subcontract.certificate'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        return {
            'doc_ids': docids, 'doc_model': 'construction.subcontract.certificate',
            'docs': docs, 'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }


class ReportCostCodeAnalysis(models.AbstractModel):
    _name = 'report.ff_construction_ultimate.report_cost_code_analysis'
    _description = 'Cost Code Analysis PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['construction.boq.line'].browse(docids).exists()
        docs.check_access('read')
        lang = self.env.user.lang or 'en_US'
        grouped = {}
        for line in docs:
            cc = line.cost_code_id
            key = cc.id if cc else 0
            if key not in grouped:
                grouped[key] = {
                    'cost_code': cc, 'lines': [],
                    'total_estimated': 0.0, 'total_actual': 0.0,
                    'total_committed': 0.0, 'total_remaining': 0.0,
                }
            grouped[key]['lines'].append(line)
            grouped[key]['total_estimated'] += line.total_estimated_cost or 0
            grouped[key]['total_actual'] += line.actual_total_cost or 0
            grouped[key]['total_committed'] += line.committed_total_cost or 0
            grouped[key]['total_remaining'] += line.remaining_budget or 0
        return {
            'doc_ids': docids, 'doc_model': 'construction.boq.line',
            'docs': docs, 'grouped_lines': list(grouped.values()),
            'data': data or {},
            'lang': lang, 'is_rtl': lang.startswith('ar'),
            'format_date': format_date, '_': _,
        }
