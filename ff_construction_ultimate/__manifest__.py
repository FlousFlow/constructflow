# -*- coding: utf-8 -*-
{
    'name': 'ConstructFlow Contracting',
    'version': '19.0.1.10.0',
    'category': 'Services/Project',
    'summary': 'Construction contracts, BOQ, materials, subcontractors and site custody',
    'description': """
ConstructFlow Contracting
=========================

Complete construction & contracting management for Odoo 19.

FEATURES
--------
• Construction Projects — with Egyptian contracting flow (retention, advance, warranty)
• BOQ Lines — hierarchical Bill of Quantities with budget control
• BOQ Import — Excel import wizard (openpyxl)
• Client Certificates — progress billing with percentage-of-completion metrics
• Subcontract Management — agreements, progress certificates, retention, vendor bills
• Material Requests — site requisition with stock integration
• Material Issues — site consumption through standard stock and accounting integration
• Site Custody — advances, petty cash, settlement workflow
• Cost Codes — hierarchical CBS with default accounts
• Labor & Equipment — daily site logs
• Retention Tracking — automatic release scheduling
• Guarantee Checks — bank guarantees management
• Flow Auditor — process compliance monitoring
• Reports — project dashboard, cost summary, overrun alerts
• Arabic Localization — comprehensive Arabic translations

Egyptian Accounting Compliance
------------------------------
• Retention percentage (5-10%)
• Advance payment recovery
• Percentage-of-completion operational and financial metrics
• Withholding-ready subcontract certificates

Security
--------
6 role-based groups: User → Site Engineer → Accountant → Project Manager → Manager → CFO

Author: Flous Flow / Mohamed Gamal
    """,
    'author': 'Flous Flow / Mohamed Gamal',
    'website': 'https://flousflow.com',
    'license': 'LGPL-3',
    'images': [
        'static/description/main_screenshot.png',
        'static/description/thumbnail.png',
        'static/description/banner.png',
    ],
    'depends': [
        'base', 'mail', 'project', 'account', 'stock', 'stock_account', 'purchase',
    ],
    'data': [
        'security/base_security.xml',
        'security/boq_guard_security.xml',
        'security/material_request_security.xml',
        'security/site_custody_security.xml',
        'security/subcontractor_security.xml',
        'security/ir.model.access.csv',
        'security/base_record_rules.xml',
        'security/boq_guard_record_rules.xml',
        'security/material_request_record_rules.xml',
        'security/site_custody_record_rules.xml',
        'security/subcontractor_record_rules.xml',
        'data/base_construction_cost_code_data.xml',
        'data/base_construction_document_type_data.xml',
        'data/base_construction_sequence_data.xml',
        'data/base_cron_jobs.xml',
        'data/site_custody_cron_jobs.xml',
        'views/base_construction_certificate_views.xml',
        'views/base_construction_contract_views.xml',
        'views/base_construction_cost_code_views.xml',
        'views/base_construction_document_type_views.xml',
        'views/base_ir_attachment_views.xml',
        'views/base_construction_flow_auditor_views.xml',
        'views/base_construction_operations_views.xml',
        'views/base_construction_required_document_rule_views.xml',
        'views/base_construction_site_views.xml',
        'views/base_guarantee_check_views.xml',
        'views/base_project_construction_egypt_views.xml',
        'views/base_project_project_views.xml',
        'views/base_res_partner_construction_views.xml',
        'views/boq_guard_construction_boq_line_views.xml',
        'views/boq_guard_construction_certificate_bridge_views.xml',
        'views/boq_guard_project_egypt_boq_extensions.xml',
        'views/boq_guard_project_project_views.xml',
        'views/boq_guard_stock_transfer_views.xml',
        'views/material_request_construction_material_request_views.xml',
        'views/material_request_stock_picking_views.xml',
        'views/material_issue_construction_material_issue_views.xml',
        'views/reports_construction_project_dashboard_views.xml',
        'views/reports_construction_report_views.xml',
        'views/reports_project_egypt_dashboard_extensions.xml',
        'views/site_custody_construction_site_custody_views.xml',
        'views/site_custody_res_config_settings_views.xml',
        'views/subcontractor_construction_subcontract_certificate_views.xml',
        'views/subcontractor_construction_subcontract_views.xml',
        'views/subcontractor_construction_variation_order_views.xml',
        'wizard/boq_import_wizard_views.xml',
        'report/boq_guard_boq_budget_actual_report.xml',
        'report/reports_construction_reports.xml',
        'report/reports_report_constructflow_templates.xml',
        'views/base_menu_views.xml',
        'views/boq_guard_menu_views.xml',
        'views/material_request_menu_views.xml',
        'views/reports_menu_views.xml',
        'views/site_custody_menu_views.xml',
        'views/subcontractor_menu_views.xml',
    ],
    'demo': [
        'demo/egyptian_residential_project.xml',
        'demo/egyptian_boq_lines.xml',
        'demo/egyptian_material_requests.xml',
        'demo/egyptian_custodies.xml',
        'demo/demo_subcontract_scenario.xml',
        'demo/egyptian_subcontracts.xml',
    ],
    'external_dependencies': {
        'python': ['openpyxl'],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'post_init_hook': '_install_arabic_translations',
    'images': ['static/description/icon.png'],
}
