# -*- coding: utf-8 -*-
"""Post-install hook: install Arabic translations directly via JSONB."""
import logging
import json
import re

_logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────
# COMPLETE ARABIC TRANSLATION MAP
# key: "model_name,field_name" → Arabic label
# ──────────────────────────────────────────────────────────
FIELD_TRANSLATIONS = {
    # ============ ConstructFlow — project.project ============
    ('project.project', 'is_construction_project'): 'مشروع إنشاءات',
    ('project.project', 'construction_project_code'): 'كود المشروع',
    ('project.project', 'analytic_account_id'): 'الحساب التحليلي',
    ('project.project', 'project_manager_id'): 'مدير المشروع',
    ('project.project', 'construction_state'): 'حالة المشروع',
    ('project.project', 'contract_value'): 'قيمة العقد',
    ('project.project', 'planned_start_date'): 'تاريخ البداية',
    ('project.project', 'planned_end_date'): 'تاريخ النهاية',
    ('project.project', 'client_id'): 'العميل',
    ('project.project', 'retention_rate'): 'نسبة التأمين (%)',
    ('project.project', 'advance_payment_rate'): 'نسبة الدفعة المقدمة (%)',
    ('project.project', 'budget_control_policy'): 'سياسة التحكم',
    ('project.project', 'budget_tolerance_percent'): 'نسبة التسامح (%)',
    ('project.project', 'contract_signing_date'): 'تاريخ توقيع العقد',
    ('project.project', 'site_handover_date'): 'تاريخ استلام الموقع',
    ('project.project', 'initial_delivery_date'): 'تاريخ التسليم الابتدائي',
    ('project.project', 'final_delivery_date'): 'تاريخ التسليم النهائي',
    ('project.project', 'project_duration_days'): 'مدة المشروع (أيام)',
    ('project.project', 'consultant_id'): 'الاستشاري',
    ('project.project', 'performance_bond_rate'): 'نسبة خطاب الضمان (%)',
    ('project.project', 'insurance_rate'): 'نسبة التأمين (%)',
    ('project.project', 'warranty_period_months'): 'مدة الضمان (شهور)',
    ('project.project', 'site_ids'): 'المواقع',

    # ============ ConstructFlow — construction.cost.code ============
    ('construction.cost.code', 'name'): 'الاسم',
    ('construction.cost.code', 'code'): 'الكود',
    ('construction.cost.code', 'company_id'): 'الشركة',
    ('construction.cost.code', 'parent_id'): 'مركز التكلفة الأب',
    ('construction.cost.code', 'child_ids'): 'مراكز التكلفة الفرعية',
    ('construction.cost.code', 'active'): 'نشط',
    ('construction.cost.code', 'cost_type'): 'نوع التكلفة',
    ('construction.cost.code', 'default_account_id'): 'الحساب الافتراضي',
    ('construction.cost.code', 'default_product_category_id'): 'فئة المنتج',
    ('construction.cost.code', 'notes'): 'ملاحظات',

    # ============ ConstructFlow — construction.site ============
    ('construction.site', 'name'): 'اسم الموقع',
    ('construction.site', 'project_id'): 'المشروع',
    ('construction.site', 'company_id'): 'الشركة',
    ('construction.site', 'location_id'): 'موقع المخزون',
    ('construction.site', 'responsible_user_id'): 'المسؤول',
    ('construction.site', 'address'): 'العنوان',
    ('construction.site', 'active'): 'نشط',
    ('construction.site', 'notes'): 'ملاحظات',

    # ============ ConstructFlow — construction.document.type ============
    ('construction.document.type', 'name'): 'الاسم',
    ('construction.document.type', 'code'): 'الكود',
    ('construction.document.type', 'required_for'): 'مطلوب لـ',
    ('construction.document.type', 'active'): 'نشط',

    # ============ ConstructFlow — construction.required.document.rule ============
    ('construction.required.document.rule', 'name'): 'الاسم',
    ('construction.required.document.rule', 'model_name'): 'اسم النموذج',
    ('construction.required.document.rule', 'document_type_id'): 'نوع المستند',
    ('construction.required.document.rule', 'project_id'): 'المشروع',
    ('construction.required.document.rule', 'cost_code_id'): 'مركز التكلفة',
    ('construction.required.document.rule', 'amount_threshold'): 'الحد الأدنى',
    ('construction.required.document.rule', 'required'): 'مطلوب',
    ('construction.required.document.rule', 'active'): 'نشط',

    # ============ ConstructFlow BOQ — project.project ============
    ('project.project', 'boq_line_ids'): 'بنود المقايسة',
    ('project.project', 'boq_line_count'): 'عدد البنود',
    ('project.project', 'total_boq_contract_amount'): 'إجمالي المقايسة',
    ('project.project', 'total_boq_estimated_cost'): 'التكلفة التقديرية',
    ('project.project', 'total_boq_actual_cost'): 'التكلفة الفعلية',
    ('project.project', 'total_boq_committed_cost'): 'التكلفة المرتبطة',
    ('project.project', 'total_boq_remaining_budget'): 'الميزانية المتبقية',
    ('project.project', 'expected_margin_amount'): 'الهامش المتوقع',
    ('project.project', 'expected_margin_percent'): 'نسبة الهامش (%)',

    # ============ ConstructFlow BOQ — construction.boq.line ============
    ('construction.boq.line', 'name'): 'البيان',
    ('construction.boq.line', 'project_id'): 'المشروع',
    ('construction.boq.line', 'company_id'): 'الشركة',
    ('construction.boq.line', 'analytic_account_id'): 'الحساب التحليلي',
    ('construction.boq.line', 'cost_code_id'): 'مركز التكلفة',
    ('construction.boq.line', 'parent_id'): 'البند الأب',
    ('construction.boq.line', 'child_ids'): 'البنود الفرعية',
    ('construction.boq.line', 'sequence'): 'التسلسل',
    ('construction.boq.line', 'section'): 'قسم',
    ('construction.boq.line', 'item_code'): 'كود البند',
    ('construction.boq.line', 'description'): 'الوصف',
    ('construction.boq.line', 'uom_id'): 'وحدة القياس',
    ('construction.boq.line', 'quantity_contract'): 'الكمية التعاقدية',
    ('construction.boq.line', 'quantity_revised'): 'الكمية المعدلة',
    ('construction.boq.line', 'quantity_done'): 'الكمية المنفذة',
    ('construction.boq.line', 'unit_sale_price'): 'سعر البيع',
    ('construction.boq.line', 'unit_estimated_cost'): 'التكلفة التقديرية للوحدة',
    ('construction.boq.line', 'total_contract_amount'): 'إجمالي التعاقد',
    ('construction.boq.line', 'total_estimated_cost'): 'التكلفة التقديرية',
    ('construction.boq.line', 'target_margin_amount'): 'الهامش المستهدف',
    ('construction.boq.line', 'target_margin_percent'): 'نسبة الهامش (%)',
    ('construction.boq.line', 'actual_material_cost'): 'تكلفة المواد الفعلية',
    ('construction.boq.line', 'actual_subcontractor_cost'): 'تكلفة المقاولين الفعلية',
    ('construction.boq.line', 'actual_labor_cost'): 'تكلفة العمالة الفعلية',
    ('construction.boq.line', 'actual_equipment_cost'): 'تكلفة المعدات الفعلية',
    ('construction.boq.line', 'actual_site_expense_cost'): 'مصاريف الموقع الفعلية',
    ('construction.boq.line', 'actual_overhead_cost'): 'مصاريف غير مباشرة فعلية',
    ('construction.boq.line', 'actual_total_cost'): 'إجمالي التكلفة الفعلية',
    ('construction.boq.line', 'committed_purchase_cost'): 'تكلفة مشتريات مرتبطة',
    ('construction.boq.line', 'committed_subcontractor_cost'): 'تكلفة مقاولين مرتبطة',
    ('construction.boq.line', 'committed_total_cost'): 'إجمالي التكلفة المرتبطة',
    ('construction.boq.line', 'remaining_budget'): 'الميزانية المتبقية',
    ('construction.boq.line', 'cost_variance_amount'): 'انحراف التكلفة',
    ('construction.boq.line', 'cost_variance_percent'): 'نسبة الانحراف (%)',
    ('construction.boq.line', 'revenue_recognized'): 'الإيراد المعترف به',
    ('construction.boq.line', 'invoiced_amount'): 'المبلغ المفوتر',
    ('construction.boq.line', 'collected_amount'): 'المبلغ المحصل',
    ('construction.boq.line', 'progress_percent'): 'نسبة التقدم (%)',
    ('construction.boq.line', 'state'): 'الحالة',
    ('construction.boq.line', 'notes'): 'ملاحظات',

    # ============ construction.boq.line — POC Revenue ============
    ('construction.boq.line', 'poc_earned_revenue'): 'الإيراد المستحق (POC)',
    ('construction.boq.line', 'over_billed_amount'): 'زيادة فوترة (خصم)',
    ('construction.boq.line', 'under_billed_amount'): 'نقص فوترة (أصل)',

    # ============ project.project — POC Revenue ============
    ('project.project', 'total_poc_earned_revenue'): 'إجمالي الإيراد المستحق',
    ('project.project', 'total_over_billed'): 'إجمالي زيادة الفوترة',
    ('project.project', 'total_under_billed'): 'إجمالي نقص الفوترة',
    ('project.project', 'billing_variance'): 'فرق الفوترة',
    ('project.project', 'actual_profit_loss'): 'الربح/الخسارة الفعلي',
    ('project.project', 'actual_margin_percent'): 'نسبة الهامش الفعلي (%)',

    # ============ ConstructFlow Material Request ============
    ('construction.material.request', 'name'): 'المرجع',
    ('construction.material.request', 'project_id'): 'المشروع',
    ('construction.material.request', 'site_id'): 'الموقع',
    ('construction.material.request', 'requested_by_id'): 'مقدم الطلب',
    ('construction.material.request', 'approved_by_id'): 'معتمد من',
    ('construction.material.request', 'company_id'): 'الشركة',
    ('construction.material.request', 'date_request'): 'تاريخ الطلب',
    ('construction.material.request', 'date_required'): 'التاريخ المطلوب',
    ('construction.material.request', 'source_location_id'): 'موقع المصدر',
    ('construction.material.request', 'destination_location_id'): 'موقع الوجهة',
    ('construction.material.request', 'state'): 'الحالة',
    ('construction.material.request', 'line_ids'): 'بنود المواد',
    ('construction.material.request', 'picking_ids'): 'تحويلات المخزون',
    ('construction.material.request', 'notes'): 'ملاحظات',
    ('construction.material.request', 'budget_override'): 'تخطي تجاوز الموازنة',

    ('construction.material.request.line', 'product_id'): 'المنتج',
    ('construction.material.request.line', 'description'): 'الوصف',
    ('construction.material.request.line', 'requested_qty'): 'الكمية المطلوبة',
    ('construction.material.request.line', 'approved_qty'): 'الكمية المعتمدة',
    ('construction.material.request.line', 'issued_qty'): 'الكمية المصروفة',
    ('construction.material.request.line', 'returned_qty'): 'الكمية المرتجعة',
    ('construction.material.request.line', 'estimated_unit_cost'): 'تكلفة الوحدة',
    ('construction.material.request.line', 'estimated_total_cost'): 'إجمالي التكلفة',
    ('construction.material.request.line', 'boq_line_id'): 'بند المقايسة',
    ('construction.material.request.line', 'cost_code_id'): 'مركز التكلفة',
    ('construction.material.request.line', 'budget_status'): 'حالة الميزانية',
    ('construction.material.request.line', 'notes'): 'ملاحظات',

    # ============ ConstructFlow Site Custody ============
    ('construction.site.custody', 'name'): 'المرجع',
    ('construction.site.custody', 'project_id'): 'المشروع',
    ('construction.site.custody', 'site_id'): 'الموقع',
    ('construction.site.custody', 'partner_id'): 'الشخص المسؤول',
    ('construction.site.custody', 'requested_by_id'): 'مقدم الطلب',
    ('construction.site.custody', 'approved_by_id'): 'معتمد من',
    ('construction.site.custody', 'company_id'): 'الشركة',
    ('construction.site.custody', 'requested_amount'): 'المبلغ المطلوب',
    ('construction.site.custody', 'approved_amount'): 'المبلغ المعتمد',
    ('construction.site.custody', 'paid_amount'): 'المبلغ المدفوع',
    ('construction.site.custody', 'settled_amount'): 'المبلغ المسوى',
    ('construction.site.custody', 'remaining_amount'): 'المبلغ المتبقي',
    ('construction.site.custody', 'date_request'): 'تاريخ الطلب',
    ('construction.site.custody', 'date_due'): 'تاريخ الاستحقاق',
    ('construction.site.custody', 'state'): 'الحالة',
    ('construction.site.custody', 'line_ids'): 'بنود التسوية',
    ('construction.site.custody', 'notes'): 'ملاحظات',

    ('construction.site.custody.settlement.line', 'date'): 'التاريخ',
    ('construction.site.custody.settlement.line', 'description'): 'الوصف',
    ('construction.site.custody.settlement.line', 'cost_code_id'): 'مركز التكلفة',
    ('construction.site.custody.settlement.line', 'boq_line_id'): 'بند المقايسة',
    ('construction.site.custody.settlement.line', 'account_id'): 'حساب المصروف',
    ('construction.site.custody.settlement.line', 'product_id'): 'المنتج',
    ('construction.site.custody.settlement.line', 'amount'): 'المبلغ',
    ('construction.site.custody.settlement.line', 'attachment_required'): 'مرفق مطلوب',
    ('construction.site.custody.settlement.line', 'state'): 'الحالة',

    # ============ ConstructFlow Subcontractor ============
    ('construction.subcontract', 'name'): 'المرجع',
    ('construction.subcontract', 'project_id'): 'المشروع',
    ('construction.subcontract', 'subcontractor_id'): 'المقاول',
    ('construction.subcontract', 'company_id'): 'الشركة',
    ('construction.subcontract', 'contract_date'): 'تاريخ العقد',
    ('construction.subcontract', 'start_date'): 'تاريخ البداية',
    ('construction.subcontract', 'end_date'): 'تاريخ النهاية',
    ('construction.subcontract', 'state'): 'الحالة',
    ('construction.subcontract', 'contract_amount'): 'قيمة العقد',
    ('construction.subcontract', 'advance_payment_amount'): 'مبلغ الدفعة المقدمة',
    ('construction.subcontract', 'advance_payment_rate'): 'نسبة الدفعة المقدمة (%)',
    ('construction.subcontract', 'retention_rate'): 'نسبة التأمين (%)',
    ('construction.subcontract', 'retention_cap_amount'): 'الحد الأقصى للتأمين',
    ('construction.subcontract', 'certified_amount'): 'المبلغ المعتمد',
    ('construction.subcontract', 'billed_amount'): 'المبلغ المفوتر',
    ('construction.subcontract', 'paid_amount'): 'المبلغ المدفوع',
    ('construction.subcontract', 'remaining_contract_amount'): 'المتبقي من العقد',
    ('construction.subcontract', 'line_ids'): 'بنود العقد',
    ('construction.subcontract', 'certificate_ids'): 'الشهادات',
    ('construction.subcontract', 'notes'): 'ملاحظات',

    ('construction.subcontract.line', 'boq_line_id'): 'بند المقايسة',
    ('construction.subcontract.line', 'cost_code_id'): 'مركز التكلفة',
    ('construction.subcontract.line', 'description'): 'الوصف',
    ('construction.subcontract.line', 'uom_id'): 'وحدة القياس',
    ('construction.subcontract.line', 'quantity'): 'الكمية التعاقدية',
    ('construction.subcontract.line', 'unit_price'): 'سعر الوحدة',
    ('construction.subcontract.line', 'subtotal'): 'الإجمالي',
    ('construction.subcontract.line', 'quantity_certified'): 'الكمية المعتمدة',
    ('construction.subcontract.line', 'amount_certified'): 'المبلغ المعتمد',
    ('construction.subcontract.line', 'remaining_quantity'): 'الكمية المتبقية',
    ('construction.subcontract.line', 'notes'): 'ملاحظات',

    ('construction.subcontract.certificate', 'name'): 'المرجع',
    ('construction.subcontract.certificate', 'subcontract_id'): 'العقد',
    ('construction.subcontract.certificate', 'project_id'): 'المشروع',
    ('construction.subcontract.certificate', 'subcontractor_id'): 'المقاول',
    ('construction.subcontract.certificate', 'date'): 'تاريخ الشهادة',
    ('construction.subcontract.certificate', 'period_from'): 'الفترة من',
    ('construction.subcontract.certificate', 'period_to'): 'الفترة إلى',
    ('construction.subcontract.certificate', 'gross_amount'): 'المبلغ الإجمالي',
    ('construction.subcontract.certificate', 'retention_amount'): 'التأمين',
    ('construction.subcontract.certificate', 'advance_deduction_amount'): 'خصم الدفعة المقدمة',
    ('construction.subcontract.certificate', 'penalty_amount'): 'غرامة',
    ('construction.subcontract.certificate', 'tax_amount'): 'ضريبة',
    ('construction.subcontract.certificate', 'net_amount'): 'الصافي',
    ('construction.subcontract.certificate', 'vendor_bill_id'): 'فاتورة المورد',
    ('construction.subcontract.certificate', 'state'): 'الحالة',
    ('construction.subcontract.certificate', 'line_ids'): 'بنود الشهادة',
    ('construction.subcontract.certificate', 'notes'): 'ملاحظات',
    ('construction.subcontract.certificate', 'budget_override'): 'تخطي تجاوز الموازنة',

    ('construction.subcontract.certificate.line', 'subcontract_line_id'): 'بند العقد',
    ('construction.subcontract.certificate.line', 'boq_line_id'): 'بند المقايسة',
    ('construction.subcontract.certificate.line', 'description'): 'الوصف',
    ('construction.subcontract.certificate.line', 'previous_qty'): 'الكمية السابقة',
    ('construction.subcontract.certificate.line', 'current_qty'): 'الكمية الحالية',
    ('construction.subcontract.certificate.line', 'cumulative_qty'): 'الكمية التراكمية',
    ('construction.subcontract.certificate.line', 'unit_price'): 'سعر الوحدة',
    ('construction.subcontract.certificate.line', 'current_amount'): 'المبلغ الحالي',
    ('construction.subcontract.certificate.line', 'cumulative_amount'): 'المبلغ التراكمي',
    ('construction.subcontract.certificate.line', 'remaining_qty'): 'الكمية المتبقية',

    # ============ ConstructFlow Reports — project.project ============
    ('project.project', 'forecast_final_cost'): 'التكلفة النهائية المتوقعة',
    ('project.project', 'expected_final_margin'): 'الهامش المتوقع',
    ('project.project', 'expected_final_margin_percent'): 'نسبة الهامش (%)',
    ('project.project', 'total_invoiced_amount'): 'إجمالي المفوتر',
    ('project.project', 'total_collected_amount'): 'إجمالي المحصل',
    ('project.project', 'open_material_request_count'): 'طلبات المواد',
    ('project.project', 'open_custody_count'): 'العهد',
    ('project.project', 'active_subcontract_count'): 'المقاولين',
    ('project.project', 'overrun_alert'): 'تنبيه التجاوز',
    ('project.project', 'overrun_warning_msg'): 'رسالة التحذير',
    ('project.project', 'boq_lines_over_budget_count'): 'بنود تجاوزت الموازنة',
    ('project.project', 'boq_budget_summary'): 'ملخص الموازنة',
    ('project.project', 'total_boq_contract_amount'): 'إجمالي المقايسة',
    ('project.project', 'total_boq_estimated_cost'): 'التكلفة التقديرية',
    ('project.project', 'total_boq_actual_cost'): 'التكلفة الفعلية',
    ('project.project', 'total_boq_committed_cost'): 'التكلفة المرتبطة',
    ('project.project', 'total_boq_remaining_budget'): 'الميزانية المتبقية',
    ('project.project', 'expected_margin_amount'): 'الهامش المتوقع',
    ('project.project', 'expected_margin_percent'): 'نسبة الهامش (%)',
    ('project.project', 'completion_percent'): 'نسبة الإتمام (%)',

    # ============ ConstructFlow — construction.guarantee.check ============
    ('construction.guarantee.check', 'name'): 'رقم الشيك',
    ('construction.guarantee.check', 'project_id'): 'المشروع',
    ('construction.guarantee.check', 'bank_name'): 'البنك المُصدر',
    ('construction.guarantee.check', 'amount'): 'القيمة',
    ('construction.guarantee.check', 'date_issue'): 'تاريخ الإصدار',
    ('construction.guarantee.check', 'date_expiry'): 'تاريخ الانتهاء',
    ('construction.guarantee.check', 'state'): 'الحالة',
    ('construction.guarantee.check', 'notes'): 'ملاحظات',
    ('construction.guarantee.check', 'company_id'): 'الشركة',
    ('construction.guarantee.check', 'currency_id'): 'العملة',

    # ============ project.project — missing fields ============
    ('project.project', 'currency_id'): 'العملة',
    ('project.project', 'contract_file'): 'نسخة العقد',
    ('project.project', 'contract_filename'): 'اسم ملف العقد',
    ('project.project', 'performance_bond_file'): 'خطاب الضمان',
    ('project.project', 'performance_bond_filename'): 'اسم ملف خطاب الضمان',
    ('project.project', 'guarantee_check_ids'): 'شيكات الضمان',
    ('project.project', 'insurance_file'): 'شهادة التأمين',
    ('project.project', 'insurance_filename'): 'اسم ملف التأمين',
    ('project.project', 'site_handover_file'): 'محضر استلام الموقع',
    ('project.project', 'site_handover_filename'): 'اسم ملف محضر الاستلام',
    ('project.project', 'boq_line_count'): 'عدد البنود',
    ('project.project', 'subcontract_ids'): 'عقود المقاولين',
    ('project.project', 'subcontract_count'): 'عدد عقود المقاولين',
    ('project.project', 'total_subcontract_amount'): 'إجمالي قيمة عقود المقاولين',
    ('project.project', 'total_subcontract_certified'): 'إجمالي المعتمد للمقاولين',
    ('project.project', 'total_subcontract_billed'): 'إجمالي المفوتر للمقاولين',
    ('project.project', 'total_subcontract_paid'): 'إجمالي المدفوع للمقاولين',
    ('project.project', 'total_subcontract_remaining'): 'المتبقي للمقاولين',
    ('project.project', 'forecast_final_cost'): 'التكلفة النهائية المتوقعة',
    ('project.project', 'expected_final_margin'): 'الهامش النهائي المتوقع',
    ('project.project', 'expected_final_margin_percent'): 'نسبة الهامش النهائي (%)',
    ('project.project', 'total_invoiced_amount'): 'إجمالي المفوتر',
    ('project.project', 'total_collected_amount'): 'إجمالي المحصل',
    ('project.project', 'open_material_request_count'): 'طلبات المواد المفتوحة',
    ('project.project', 'open_custody_count'): 'العهد المفتوحة',
    ('project.project', 'active_subcontract_count'): 'عقود المقاولين النشطة',
    ('project.project', 'overrun_alert'): 'تنبيه تجاوز',
    ('project.project', 'overrun_warning_msg'): 'رسالة تحذير التجاوز',

    # ============ res.partner — missing fields ============
    ('res.partner', 'construction_project_ids'): 'مشاريع الإنشاءات',
    ('res.partner', 'construction_project_count'): 'عدد المشاريع',
    ('res.partner', 'construction_analytic_account_ids'): 'الحسابات التحليلية للمشاريع',

    # ============ construction.required.document.rule — missing ============
    ('construction.required.document.rule', 'company_id'): 'الشركة',
    ('construction.required.document.rule', 'currency_id'): 'العملة',

    # ============ construction.boq.line — missing fields ============
    ('construction.boq.line', 'product_id'): 'المنتج',
    ('construction.boq.line', 'account_id'): 'حساب المصروف/الإيراد',
    ('construction.boq.line', 'currency_id'): 'العملة',
    ('construction.boq.line', 'product_type'): 'نوع المنتج',
    ('construction.boq.line', 'is_storable'): 'تتبع المخزون',

    # ============ account.move + account.move.line — missing ============
    ('account.move', 'boq_line_id'): 'بند المقايسة',
    ('account.move', 'project_id'): 'المشروع',
    ('account.move.line', 'boq_line_id'): 'بند المقايسة',
    ('account.move.line', 'cost_code_id'): 'مركز التكلفة',
    ('account.move.line', 'project_id'): 'المشروع',

    # ============ purchase.order + purchase.order.line — missing ============
    ('purchase.order', 'boq_line_id'): 'بند المقايسة',
    ('purchase.order', 'project_id'): 'المشروع',
    ('purchase.order.line', 'boq_line_id'): 'بند المقايسة',
    ('purchase.order.line', 'cost_code_id'): 'مركز التكلفة',
    ('purchase.order.line', 'project_id'): 'المشروع',
    ('purchase.order.line', 'analytic_account_id'): 'الحساب التحليلي',

    # ============ stock.move + stock.picking — missing ============
    ('stock.move', 'boq_line_id'): 'بند المقايسة',
    ('stock.move', 'cost_code_id'): 'مركز التكلفة',
    ('stock.move', 'project_id'): 'المشروع',
    ('stock.move', 'analytic_account_id'): 'الحساب التحليلي',
    ('stock.picking', 'project_id'): 'المشروع',
    ('stock.picking', 'analytic_account_id'): 'الحساب التحليلي',

    # ============ construction.material.request — missing ============
    ('construction.material.request', 'analytic_account_id'): 'الحساب التحليلي',
    ('construction.material.request', 'picking_count'): 'عدد التحويلات',

    ('construction.material.request.line', 'request_id'): 'طلب المواد',
    ('construction.material.request.line', 'uom_id'): 'وحدة القياس',
    ('construction.material.request.line', 'currency_id'): 'العملة',
    ('construction.material.request.line', 'project_id'): 'المشروع',
    ('construction.material.request.line', 'company_id'): 'الشركة',
    ('construction.material.request.line', 'analytic_account_id'): 'الحساب التحليلي',

    # ============ stock.picking/stock.move MR extensions — missing ============
    ('stock.picking', 'material_request_id'): 'طلب المواد',
    ('stock.move', 'material_request_line_id'): 'بند طلب المواد',

    # ============ construction.site.custody — missing ============
    ('construction.site.custody', 'analytic_account_id'): 'الحساب التحليلي',
    ('construction.site.custody', 'currency_id'): 'العملة',
    ('construction.site.custody', 'attachment_count'): 'عدد المرفقات',
    ('construction.site.custody', 'payment_journal_id'): 'دفتر الدفع',
    ('construction.site.custody', 'payment_account_id'): 'حساب المصدر',
    ('construction.site.custody', 'payment_move_id'): 'قيد الدفع',

    ('construction.site.custody.settlement.line', 'custody_id'): 'العهدة',
    ('construction.site.custody.settlement.line', 'analytic_account_id'): 'الحساب التحليلي',
    ('construction.site.custody.settlement.line', 'attachment_ids'): 'المرفقات',

    # ============ res.company + res.config.settings — missing ============
    ('res.company', 'custody_advance_account_id'): 'حساب عهد مستحقة',
    ('res.company', 'custody_payment_journal_id'): 'دفتر دفع العهد',
    ('res.config.settings', 'custody_advance_account_id'): 'حساب عهد مستحقة',
    ('res.config.settings', 'custody_payment_journal_id'): 'دفتر دفع العهد',

    # ============ construction.subcontract — missing ============
    ('construction.subcontract', 'analytic_account_id'): 'الحساب التحليلي',
    ('construction.subcontract', 'currency_id'): 'العملة',
    ('construction.subcontract', 'certificate_count'): 'عدد الشهادات',
    ('construction.subcontract', 'vo_ids'): 'أوامر التغيير',
    ('construction.subcontract', 'vo_count'): 'عدد أوامر التغيير',

    ('construction.subcontract.line', 'subcontract_id'): 'عقد المقاول',
    ('construction.subcontract.line', 'product_id'): 'المنتج',
    ('construction.subcontract.line', 'currency_id'): 'العملة',
    ('construction.subcontract.line', 'company_id'): 'الشركة',
    ('construction.subcontract.line', 'project_id'): 'المشروع',
    ('construction.subcontract.line', 'quantity_certified'): 'الكمية المعتمدة',
    ('construction.subcontract.line', 'amount_certified'): 'القيمة المعتمدة',
    ('construction.subcontract.line', 'remaining_quantity'): 'الكمية المتبقية',

    # ============ construction.subcontract.certificate — missing ============
    ('construction.subcontract.certificate', 'company_id'): 'الشركة',
    ('construction.subcontract.certificate', 'currency_id'): 'العملة',
    ('construction.subcontract.certificate', 'purchase_order_id'): 'أمر الشراء',
    ('construction.subcontract.certificate', 'budget_override'): 'تخطي تجاوز الموازنة',

    ('construction.subcontract.certificate.line', 'certificate_id'): 'الشهادة',

    # ============ construction.variation.order — ENTIRE MODEL ============
    ('construction.variation.order', 'name'): 'المرجع',
    ('construction.variation.order', 'subcontract_id'): 'عقد المقاول',
    ('construction.variation.order', 'project_id'): 'المشروع',
    ('construction.variation.order', 'subcontractor_id'): 'المقاول',
    ('construction.variation.order', 'date'): 'التاريخ',
    ('construction.variation.order', 'vo_type'): 'النوع',
    ('construction.variation.order', 'amount'): 'المبلغ',
    ('construction.variation.order', 'previous_contract_amount'): 'قيمة العقد السابقة',
    ('construction.variation.order', 'new_contract_amount'): 'قيمة العقد الجديدة',
    ('construction.variation.order', 'currency_id'): 'العملة',
    ('construction.variation.order', 'company_id'): 'الشركة',
    ('construction.variation.order', 'reason'): 'السبب',
    ('construction.variation.order', 'state'): 'الحالة',
    ('construction.variation.order', 'notes'): 'ملاحظات',

    # ============ construction.boq.import.wizard — ENTIRE MODEL ============
    ('construction.boq.import.wizard', 'project_id'): 'المشروع',
    ('construction.boq.import.wizard', 'file'): 'ملف الإكسيل',
    ('construction.boq.import.wizard', 'file_name'): 'اسم الملف',
    ('construction.boq.import.wizard', 'allow_create_cost_codes'): 'السماح بإنشاء مراكز تكلفة',
    ('construction.boq.import.wizard', 'allow_duplicate_items'): 'السماح بتكرار البنود',
    ('construction.boq.import.wizard', 'company_id'): 'الشركة',
    ('construction.boq.import.wizard', 'result_summary'): 'ملخص الاستيراد',

    # ============ construction.certificate ============
    ('construction.certificate', 'name'): 'المرجع',
    ('construction.certificate', 'project_id'): 'المشروع',
    ('construction.certificate', 'client_id'): 'العميل',
    ('construction.certificate', 'date'): 'تاريخ الشهادة',
    ('construction.certificate', 'period_from'): 'الفترة من',
    ('construction.certificate', 'period_to'): 'الفترة إلى',
    ('construction.certificate', 'line_ids'): 'بنود الشهادة',
    ('construction.certificate', 'previous_progress'): 'نسبة التقدم السابقة',
    ('construction.certificate', 'current_progress'): 'نسبة التقدم الحالية',
    ('construction.certificate', 'contract_value'): 'قيمة العقد',
    ('construction.certificate', 'previous_certified'): 'المعتمد سابقاً',
    ('construction.certificate', 'current_certified'): 'المعتمد الحالي',
    ('construction.certificate', 'gross_amount'): 'المبلغ الإجمالي',
    ('construction.certificate', 'advance_recovery'): 'استرداد الدفعة المقدمة',
    ('construction.certificate', 'retention_amount'): 'التأمين',
    ('construction.certificate', 'other_deductions'): 'خصومات أخرى',
    ('construction.certificate', 'net_amount'): 'المبلغ الصافي',
    ('construction.certificate', 'tax_amount'): 'الضريبة',
    ('construction.certificate', 'attachment_ids'): 'المرفقات',
    ('construction.certificate', 'message_attachment_count'): 'عدد المرفقات',
    ('construction.certificate', 'invoice_id'): 'فاتورة العميل',
    ('construction.certificate', 'currency_id'): 'العملة',
    ('construction.certificate', 'company_id'): 'الشركة',
    ('construction.certificate', 'approved_by'): 'معتمد من',
    ('construction.certificate', 'approved_date'): 'تاريخ الاعتماد',
    ('construction.certificate', 'state'): 'الحالة',
    ('construction.certificate', 'notes'): 'ملاحظات',
    ('construction.certificate', 'budget_override'): 'تخطي تجاوز الموازنة',

    # ============ construction.certificate.line ============
    ('construction.certificate.line', 'sequence'): 'التسلسل',
    ('construction.certificate.line', 'certificate_id'): 'الشهادة',
    ('construction.certificate.line', 'description'): 'الوصف',
    ('construction.certificate.line', 'boq_line_id'): 'بند المقايسة',
    ('construction.certificate.line', 'cost_code_id'): 'مركز التكلفة',
    ('construction.certificate.line', 'previous_qty'): 'الكمية السابقة',
    ('construction.certificate.line', 'current_qty'): 'الكمية الحالية',
    ('construction.certificate.line', 'cumulative_qty'): 'الكمية التراكمية',
    ('construction.certificate.line', 'unit_price'): 'سعر الوحدة',
    ('construction.certificate.line', 'current_amount'): 'المبلغ الحالي',
    ('construction.certificate.line', 'currency_id'): 'العملة',

    # ============ construction.boq.line — certificate bridge ============
    ('construction.boq.line', 'certificate_line_ids'): 'بنود الشهادات',
    ('construction.boq.line', 'certified_qty'): 'الكمية المعتمدة',
    ('construction.boq.line', 'certified_amount'): 'المبلغ المعتمد',

    # ============ construction.advance ============
    ('construction.advance', 'name'): 'المرجع',
    ('construction.advance', 'project_id'): 'المشروع',
    ('construction.advance', 'client_id'): 'العميل',
    ('construction.advance', 'amount'): 'المبلغ',
    ('construction.advance', 'recovered_amount'): 'المبلغ المسترد',
    ('construction.advance', 'remaining_amount'): 'المبلغ المتبقي',
    ('construction.advance', 'recovery_percent'): 'نسبة الاسترداد (%)',
    ('construction.advance', 'date'): 'تاريخ الدفعة',
    ('construction.advance', 'currency_id'): 'العملة',
    ('construction.advance', 'company_id'): 'الشركة',
    ('construction.advance', 'payment_id'): 'الدفعة',
    ('construction.advance', 'state'): 'الحالة',
    ('construction.advance', 'notes'): 'ملاحظات',

    # ============ construction.retention ============
    ('construction.retention', 'name'): 'المرجع',
    ('construction.retention', 'project_id'): 'المشروع',
    ('construction.retention', 'certificate_id'): 'الشهادة',
    ('construction.retention', 'amount'): 'المبلغ',
    ('construction.retention', 'release_date'): 'تاريخ الإفراج',
    ('construction.retention', 'state'): 'الحالة',
    ('construction.retention', 'currency_id'): 'العملة',
    ('construction.retention', 'company_id'): 'الشركة',
    ('construction.retention', 'notes'): 'ملاحظات',

    # ============ construction.labor ============
    ('construction.labor', 'name'): 'المرجع',
    ('construction.labor', 'project_id'): 'المشروع',
    ('construction.labor', 'date'): 'التاريخ',
    ('construction.labor', 'trade'): 'المهنة',
    ('construction.labor', 'worker_count'): 'عدد العمال',
    ('construction.labor', 'hours'): 'الساعات',
    ('construction.labor', 'rate_per_hour'): 'سعر الساعة',
    ('construction.labor', 'total_cost'): 'التكلفة الإجمالية',
    ('construction.labor', 'cost_code_id'): 'مركز التكلفة',
    ('construction.labor', 'boq_line_id'): 'بند المقايسة',
    ('construction.labor', 'site_id'): 'الموقع',
    ('construction.labor', 'currency_id'): 'العملة',
    ('construction.labor', 'company_id'): 'الشركة',
    ('construction.labor', 'notes'): 'ملاحظات',

    # ============ construction.equipment ============
    # ... (existing fields) ...
    ('construction.equipment', 'name'): 'اسم المعدة',
    ('construction.equipment', 'project_id'): 'المشروع',
    ('construction.equipment', 'date'): 'التاريخ',
    ('construction.equipment', 'equipment_type'): 'النوع',
    ('construction.equipment', 'hours_used'): 'ساعات العمل',
    ('construction.equipment', 'daily_rate'): 'سعر اليومية',
    ('construction.equipment', 'total_cost'): 'التكلفة الإجمالية',
    ('construction.equipment', 'cost_code_id'): 'مركز التكلفة',
    ('construction.equipment', 'site_id'): 'الموقع',
    ('construction.equipment', 'currency_id'): 'العملة',
    ('construction.equipment', 'company_id'): 'الشركة',
    ('construction.equipment', 'notes'): 'ملاحظات',

    # ============ construction.flow.auditor ============
    ('construction.flow.auditor', 'name'): 'مرجع التدقيق',
    ('construction.flow.auditor', 'project_id'): 'المشروع',
    ('construction.flow.auditor', 'date'): 'تاريخ التدقيق',
    ('construction.flow.auditor', 'auditor_id'): 'المدقق',
    ('construction.flow.auditor', 'budget_health'): '١. صحة الميزانية',
    ('construction.flow.auditor', 'budget_overrun_percent'): 'نسبة تجاوز الميزانية',
    ('construction.flow.auditor', 'schedule_health'): '٢. صحة الجدول',
    ('construction.flow.auditor', 'schedule_days_behind'): 'أيام التأخير',
    ('construction.flow.auditor', 'billing_health'): '٣. صحة الفوترة',
    ('construction.flow.auditor', 'billing_gap_percent'): 'فجوة الفوترة %',
    ('construction.flow.auditor', 'collection_health'): '٤. صحة التحصيل',
    ('construction.flow.auditor', 'collection_gap'): 'فجوة التحصيل',
    ('construction.flow.auditor', 'subcontractor_health'): '٥. مخاطر المقاولين',
    ('construction.flow.auditor', 'unpaid_subcontractor_amount'): 'مستحقات المقاولين',
    ('construction.flow.auditor', 'document_health'): '٦. صحة المستندات',
    ('construction.flow.auditor', 'missing_documents_count'): 'المستندات الناقصة',
    ('construction.flow.auditor', 'custody_health'): '٧. مخاطر العهد',
    ('construction.flow.auditor', 'overdue_custody_count'): 'العهد المتأخرة',
    ('construction.flow.auditor', 'overall_risk_score'): 'تقييم المخاطر',
    ('construction.flow.auditor', 'overall_risk_level'): 'مستوى المخاطر',
    ('construction.flow.auditor', 'action_required'): 'الإجراءات المطلوبة',
    ('construction.flow.auditor', 'currency_id'): 'العملة',
    ('construction.flow.auditor', 'company_id'): 'الشركة',
    ('construction.flow.auditor', 'notes'): 'ملاحظات المدقق',

    # ============ construction.contract ============
    ('construction.contract', 'name'): 'مرجع العقد',
    ('construction.contract', 'project_id'): 'المشروع',
    ('construction.contract', 'contract_type'): 'نوع العقد',
    ('construction.contract', 'partner_id'): 'الطرف الآخر',
    ('construction.contract', 'contract_value'): 'قيمة العقد',
    ('construction.contract', 'revised_contract_value'): 'القيمة المعدلة',
    ('construction.contract', 'retention_percent'): 'نسبة الحجز (%)',
    ('construction.contract', 'retention_limit'): 'الحد الأقصى للحجز',
    ('construction.contract', 'advance_percent'): 'نسبة الدفعة المقدمة (%)',
    ('construction.contract', 'advance_amount'): 'مبلغ الدفعة المقدمة',
    ('construction.contract', 'date_signing'): 'تاريخ التوقيع',
    ('construction.contract', 'date_start'): 'تاريخ البداية',
    ('construction.contract', 'date_end'): 'تاريخ النهاية',
    ('construction.contract', 'warranty_period_months'): 'مدة الضمان (شهور)',
    ('construction.contract', 'payment_terms'): 'شروط الدفع',
    ('construction.contract', 'performance_bond_rate'): 'نسبة خطاب الضمان (%)',
    ('construction.contract', 'insurance_rate'): 'نسبة التأمين (%)',
    ('construction.contract', 'contract_file'): 'ملف العقد',
    ('construction.contract', 'contract_filename'): 'اسم الملف',
    ('construction.contract', 'variation_order_ids'): 'الأوامر التغييرية',
    ('construction.contract', 'vo_count'): 'عدد الأوامر التغييرية',
    ('construction.contract', 'certificate_ids'): 'المستخلصات',
    ('construction.contract', 'state'): 'الحالة',
    ('construction.contract', 'currency_id'): 'العملة',
    ('construction.contract', 'company_id'): 'الشركة',
    ('construction.contract', 'notes'): 'ملاحظات',

    # ============ construction.contract.variation.order (Client) ============
    ('construction.contract.variation.order', 'name'): 'المرجع',
    ('construction.contract.variation.order', 'contract_id'): 'العقد',
    ('construction.contract.variation.order', 'project_id'): 'المشروع',
    ('construction.contract.variation.order', 'partner_id'): 'العميل',
    ('construction.contract.variation.order', 'date'): 'التاريخ',
    ('construction.contract.variation.order', 'vo_type'): 'النوع',
    ('construction.contract.variation.order', 'amount'): 'المبلغ',
    ('construction.contract.variation.order', 'previous_contract_value'): 'قيمة العقد السابقة',
    ('construction.contract.variation.order', 'new_contract_value'): 'قيمة العقد الجديدة',
    ('construction.contract.variation.order', 'reason'): 'سبب التغيير',
    ('construction.contract.variation.order', 'approved_by'): 'معتمد من',
    ('construction.contract.variation.order', 'approved_date'): 'تاريخ الاعتماد',
    ('construction.contract.variation.order', 'state'): 'الحالة',
    ('construction.contract.variation.order', 'currency_id'): 'العملة',
    ('construction.contract.variation.order', 'company_id'): 'الشركة',
    ('construction.contract.variation.order', 'notes'): 'ملاحظات',

    # ============ construction.certificate — contract link ============
    ('construction.certificate', 'contract_id'): 'العقد',
}


# ──────────────────────────────────────────────────────────
# VIEW STRING TRANSLATION MAP
# key: English string → Arabic string
# Used to inject ar_001 into ir.ui.view arch_db JSONB
# ──────────────────────────────────────────────────────────
VIEW_STRING_TRANSLATIONS = {
    # ── Forms ──
    'Construction Project': 'مشروع إنشاءات',
    'Document Type': 'نوع المستند',
    'Cost Code': 'مركز تكلفة',
    'Site': 'موقع',
    'Required Document Rule': 'قاعدة مستند مطلوب',
    'BOQ Line': 'بند مقايسة',
    'Material Request': 'طلب مواد',
    'Site Custody': 'عهدة موقع',
    'Subcontract': 'عقد مقاول',
    'Certificate': 'شهادة',
    'Import BOQ from Excel': 'استيراد المقايسة من Excel',

    # ── Pages / Tabs ──
    'Construction': 'الإنشاءات',
    'Project Data': 'بيانات المشروع',
    'Contract &amp; Dates': 'العقد والتواريخ',
    'Financial Data': 'البيانات المالية',
    'Cost Centers &amp; Sites': 'مراكز التكلفة والمواقع',
    'BOQ Lines': 'بنود المقايسة',
    'Quantities &amp; Prices': 'الكميات والأسعار',
    'Costs': 'التكاليف',
    'Budget Analysis': 'تحليل الميزانية',
    'Revenue': 'الإيرادات',
    'Notes': 'ملاحظات',

    # ── Header Buttons ──
    'BOQ': 'المقايسة',
    'Materials': 'المواد',
    'Custody': 'العهد',
    'Subcontracts': 'المقاولون',
    'Submit': 'تقديم',
    'Approve': 'اعتماد',
    'Lock': 'قفل',
    'Close': 'إغلاق',
    'Reset to Draft': 'إعادة لمسودة',
    'Reject': 'رفض',
    'Cancel': 'إلغاء',
    'Create Stock Transfer': 'إنشاء تحويل مخزون',
    'Register Payment': 'تسجيل دفعة',
    'Submit Settlement': 'تقديم التسوية',
    'Approve Settlement': 'اعتماد التسوية',
    'Activate': 'تنشيط',
    'Suspend': 'تعليق',
    'Resume': 'استئناف',
    'Engineer Approve': 'اعتماد المهندس',
    'Accountant Review': 'مراجعة المحاسب',
    'Create Vendor Bill': 'إنشاء فاتورة مورد',
    'View Vendor Bill': 'عرض فاتورة المورد',
    'Import': 'استيراد',

    # ── Groups / Separators ──
    'Basic Information': 'معلومات أساسية',
    'Project Parties': 'أطراف المشروع',
    'Site Information': 'معلومات الموقع',
    'Construction Settings': 'إعدادات الإنشاءات',
    'Contract &amp; Financial': 'العقد والمالية',
    'Dates': 'التواريخ',
    'Contract Dates': 'تواريخ العقد',
    'Guarantees &amp; Insurance': 'الضمانات والتأمين',
    'Contract Values &amp; Rates': 'قيم ونسب العقد',
    'Budget Control': 'التحكم في الميزانية',
    'Sites': 'المواقع',
    'Default Cost Centers': 'مراكز التكلفة الافتراضية',
    'Project Sites': 'مواقع المشروع',
    'BOQ &amp; Cost Summary': 'ملخص المقايسة والتكاليف',
    'BOQ &amp; Costs': 'المقايسة والتكاليف',
    'BOQ Summary': 'ملخص المقايسة',
    'Hierarchy': 'الهيكل',
    'Defaults': 'الافتراضيات',
    'Computed Totals': 'الإجماليات المحتسبة',
    'Actual Costs': 'التكاليف الفعلية',
    'Committed Costs': 'التكاليف المرتبطة',
    'Stock Locations': 'مواقع المخزون',
    'Material Lines': 'بنود المواد',
    'Amounts': 'المبالغ',
    'Settlement Lines': 'بنود التسوية',
    'Financial Settings': 'الإعدادات المالية',
    'Summary': 'ملخص',
    'Contract Lines': 'بنود العقد',
    'Certificate Lines': 'بنود الشهادة',
    'Dashboard': 'لوحة القيادة',
    'Profitability &amp; Collection': 'الربحية والتحصيل',
    'Expected Profitability': 'الربحية المتوقعة',
    'Invoicing &amp; Collection': 'الفوترة والتحصيل',
    'Expected Excel Columns': 'أعمدة الإكسيل المتوقعة',
    'Results': 'النتائج',

    # ── Tree / List Titles ──
    'Project Cost Summary': 'ملخص تكاليف المشروع',
    'Overrun Alerts': 'تنبيهات التجاوز',
    'BOQ Overrun Lines': 'بنود التجاوز في المقايسة',
    'Materials Issued to Site': 'المواد المصروفة للموقع',
    'Site Custody Report': 'تقرير عهد الموقع',
    'Subcontractor Certificate Report': 'تقرير شهادات المقاولين',
    'Cost Code Analysis': 'تحليل مراكز التكلفة',

    # ── Search Filters ──
    'Active': 'نشط',
    'Draft': 'مسودة',
    'Submitted': 'مقدم',
    'Approved': 'معتمد',
    'Issued': 'مصروف',
    'Open': 'مفتوح',
    'Overdue': 'متجاوز',
    'Over Budget': 'متجاوز الميزانية',
    'Items Only': 'البنود فقط',
    'Settled': 'مسوى',

    # ── Action Names ──
    'Construction Projects': 'مشاريع الإنشاءات',
    'Document Types': 'أنواع المستندات',
    'Cost Codes': 'مراكز التكلفة',
    'Required Document Rules': 'قواعد المستندات المطلوبة',
    'Material Requests': 'طلبات المواد',
    'Site Custodies': 'عهد الموقع',
    'Certificates': 'الشهادات',

    # ── Additional Buttons ──
    '🔄 Refresh Costs': '🔄 تحديث التكاليف',
    'Create Purchase Order': 'إنشاء أمر شراء',
    'View Purchase Order': 'عرض أمر الشراء',
    '🚀 Create PO & Bill': '🚀 إنشاء أمر شراء وفاتورة',
    'Apply': 'تطبيق',
    'Expire': 'انتهاء',
    'Return': 'إرجاع',
    'Cash': 'صرف',
    'Confirm Payment': 'تأكيد الصرف',

    # ── Additional Pages/Groups/Separators ──
    'Contract &amp; Dates': 'العقد والتواريخ',
    'Documents &amp; Attachments': 'المستندات والمرفقات',
    'Quantities &amp; Prices': 'الكميات والأسعار',
    'Quantities (Project Level)': 'الكميات (مستوى المشروع)',
    'Total Qty (Full Project)': 'إجمالي الكمية (المشروع كامل)',
    'Revised Qty (Variations)': 'الكمية المعدلة (تغييرات)',
    'Unit Price (Project Budget)': 'سعر الوحدة (ميزانية المشروع)',
    'Unit Cost (Estimate)': 'تكلفة الوحدة (تقديرية)',
    'Total Actual Cost': 'إجمالي التكلفة الفعلية',
    'Core Contract Documents': 'مستندات العقد الأساسية',
    'Insurance &amp; Handover': 'التأمين واستلام الموقع',
    'Guarantees &amp; Insurance': 'الضمانات والتأمين',
    'Contract Values &amp; Rates': 'قيم ونسب العقد',
    'Configuration': 'الإعدادات',

    # ── Additional Form/Tree Titles ──
    'Site Custody': 'عهدة موقع',
    'Subcontract': 'عقد مقاول',
    'Variation Order': 'أمر تغيير',
    'Certificate': 'شهادة',
    'Guarantee Check': 'شيك ضمان',
    'Guarantee Checks': 'شيكات الضمان',
    'Material Request': 'طلب مواد',
    'BOQ Line': 'بند مقايسة',
    'Import BOQ from Excel': 'استيراد المقايسة من Excel',

    # ── 🚀 Create PO &amp; Bill entity fix ──
    '🚀 Create PO &amp; Bill': '🚀 إنشاء أمر شراء وفاتورة',

    # ── Flow Auditor view strings ──
    '1. Budget': '١. صحة الميزانية',
    '2. Schedule': '٢. صحة الجدول',
    '3. Billing': '٣. صحة الفوترة',
    '4. Collection': '٤. صحة التحصيل',
    '5. Subcontractor Risk': '٥. مخاطر المقاولين',
    '6. Documents': '٦. صحة المستندات',
    '7. Site Custody': '٧. مخاطر العهد',

    # ── Guarantee Check filters ──
    'Expired': 'منتهي',
    'Returned': 'مرتجع',
    'Cashed': 'مصروف',
    'Active or Expiring Soon': 'نشط أو يقترب انتهاؤه',

    # ── Partner view ──
    'Projects': 'المشاريع',
    'Analytic': 'تحليلي',
    'Analytic Report for All Projects': 'تقرير تحليلي لكل المشاريع',
    'Analytic Summary': 'ملخص تحليلي',

    # ── Certificate lines ──
    'Lines': 'البنود',
    'Line': 'البند',
    'State': 'الحالة',

    # ── Labor ──
    'Trade': 'المهنة',

    # ── Contract VO ──
    'VOs': 'أوامر التغيير',
    'Type': 'النوع',

    # ── Subcontract certificate ──
    'Budget Override': 'تخطي تجاوز الموازنة',

    # ── Variation order ──
    'Contract Impact': 'تأثير العقد',
    'Justification': 'المبررات',

    # ── BOQ line ──
    'Certified Totals': 'الإجماليات المعتمدة',

    # ── Budget report ──
    'Cost Overrun': 'تجاوز التكلفة',

    # ── Forecast ──
    'Forecast': 'التوقع',

    # ── Custody Settings ──
    'Custody Accounting Settings': 'إعدادات محاسبة العهد',
    'Site Custody Account': 'حساب عهد الموقع',
    'Default Custody Account': 'حساب العهد الافتراضي',
    'Default Payment Journal': 'دفتر الدفع الافتراضي',

    # ── Additional Menus ──
    'ConstructFlow': 'ConstructFlow',
    'Site Operations': 'عمليات الموقع',
    'Sites': 'المواقع',
    'Setup': 'الإعدادات',
    'Document Types': 'أنواع المستندات',
    'Cost Codes': 'مراكز التكلفة',
    'Required Document Rules': 'قواعد المستندات المطلوبة',
    'BOQ & Budget': 'المقايسة والموازنة',
    'BOQ Lines': 'بنود المقايسة',
    'Import BOQ': 'استيراد المقايسة',
    'Subcontractors': 'المقاولون',
    'Subcontracts': 'عقود المقاولين',
    'Certificates': 'الشهادات',
    'Reports': 'التقارير',
    'Project Cost Summary': 'ملخص تكاليف المشروع',
    'BOQ Overrun Lines': 'بنود تجاوز المقايسة',
    'Overrun Alerts': 'تنبيهات التجاوز',
    'Materials Issued to Site': 'المواد المصروفة للموقع',
    'Site Custody Report': 'تقرير عهد الموقع',
    'Subcontractor Certificate Report': 'تقرير شهادات المقاولين',
    'Cost Code Analysis': 'تحليل مراكز التكلفة',
    'Dashboard': 'لوحة القيادة',
    'Material Requests': 'طلبات المواد',
    'Site Custodies': 'عهد المواقع',
    'Stock Transfers': 'تحويلات المخزون',
    'Custody Settings': 'إعدادات العهد',
    'Custody Accounting': 'محاسبة العهد',
    'BOQ Report': 'تقرير المقايسة',
    'Subcontract Certificate': 'شهادة مقاول',

    # ── Placeholders ──
    'BOQ Item Description...': 'وصف بند المقايسة...',
    'Detailed description...': 'وصف تفصيلي...',
    'Internal notes...': 'ملاحظات داخلية...',

    # ── Additional Field Label Overrides ──
    'Total Qty (Full Project)': 'إجمالي الكمية (المشروع كامل)',
    'Revised Qty (Variations)': 'الكمية المعدلة (تغييرات)',
    'Unit Price (Project Budget)': 'سعر الوحدة (ميزانية المشروع)',
    'Unit Cost (Estimate)': 'تكلفة الوحدة (تقديرية)',
    'Total Actual Cost': 'إجمالي التكلفة الفعلية',

    # ── Certificate ──
    'Client Certificates': 'شهادات العميل',
    'Client Certificate': 'شهادة العميل',
    'Certificate Lines': 'بنود الشهادة',
    'Certificate Line': 'بند الشهادة',
    'Create Invoice': 'إنشاء الفاتورة',
    'Reject': 'رفض',
    'Draft': 'مسودة',
    'Submitted': 'مقدم',
    'Approved': 'معتمد',
    'Invoiced': 'مفوتر',
    'Paid': 'مدفوع',
    'Rejected': 'مرفوض',
    'Cancelled': 'ملغي',
    'Progress': 'التقدم',
    'Financial': 'المالية',
    'Attachments': 'المرفقات',
    'Approval': 'الاعتماد',

    # ── Advances ──
    'Client Advances': 'الدفعات المقدمة',
    'Client Advance Payment': 'الدفعة المقدمة من العميل',
    'Recovery Status': 'حالة الاسترداد',
    'Partially Recovered': 'مسترد جزئياً',
    'Fully Recovered': 'مسترد بالكامل',

    # ── Retention ──
    'Retentions': 'التأمينات',
    'Retention': 'تأمين',
    'Release': 'إفراج',
    'Due for Release': 'مستحق للإفراج',
    'Held': 'محتجز',
    'Released': 'مفرج عنه',

    # ── Labor ──
    'Labor': 'العمالة',
    'Labor Log': 'سجل العمالة',
    'Today': 'اليوم',
    'Cost Allocation': 'تخصيص التكلفة',

    # ── Equipment ──
    'Equipment': 'المعدات',
    'Equipment Log': 'سجل المعدات',
    'Owned': 'مملوكة',
    'Rented': 'مؤجرة',

    # ── New Menus ──
    'Finance': 'المالية',
    'Client Certificates': 'شهادات العميل',
    'Client Advances': 'الدفعات المقدمة',
    'Retentions': 'التأمينات',

    # ── New Trades ──
    'Steel Fixer': 'حداد',
    'Carpenter': 'نجار',
    'Mason': 'بناء',
    'Electrician': 'كهربائي',
    'Plumber': 'سباك',
    'Painter': 'دهان',
    'Tiler': 'بلاط',
    'General Laborer': 'عامل',
    'Equipment Operator': 'مشغل معدات',
    'Other': 'أخرى',

    # ── POC Revenue Recognition ──
    'POC Revenue Recognition': 'محاسبة الإيراد بطريقة نسبة الإتمام',
    'Billing Status': 'حالة الفوترة',
    'POC Earned Revenue': 'الإيراد المستحق (POC)',
    'Over-Billed (Liability)': 'زيادة فوترة (خصم)',
    'Under-Billed (Asset)': 'نقص فوترة (أصل)',
    'POC Revenue': 'إيراد نسبة الإتمام',
    'Project P&amp;L': 'أرباح وخسائر المشروع',
    'Actual Profit / Loss': 'الربح/الخسارة الفعلي',
    'Actual Margin %': 'نسبة الهامش الفعلية (%)',

    # ── Flow Auditor ──
    'Flow Audit': 'تدقيق التدفق',
    'Flow Audits': 'تدقيقات التدفق',
    'Health Checks': 'فحوصات السلامة',
    'Actions Required': 'الإجراءات المطلوبة',
    'Overall Risk Score': 'تقييم المخاطر الكلي',
    'Overall Risk Level': 'مستوى المخاطر العام',
    'Low Risk — Project Healthy': 'مخاطر منخفضة — المشروع سليم',
    'Medium Risk — Attention Needed': 'مخاطر متوسطة — يحتاج متابعة',
    'High Risk — Immediate Action Required': 'مخاطر عالية — إجراء فوري مطلوب',
    'Green — Within Budget': 'أخضر — ضمن الميزانية',
    'Yellow — Budget Warning': 'أصفر — تحذير ميزانية',
    'Red — Over Budget': 'أحمر — تجاوز الميزانية',
    'Green — On Schedule': 'أخضر — على الجدول',
    'Yellow — Slight Delay': 'أصفر — تأخير بسيط',
    'Red — Significant Delay': 'أحمر — تأخير كبير',
    'Green — Billing Matches Progress': 'أخضر — الفوترة تطابق التقدم',
    'Yellow — Slight Under-Billing': 'أصفر — نقص فوترة بسيط',
    'Red — Significant Under/Over Billing': 'أحمر — نقص/زيادة فوترة كبير',
    'Green — Collections on Track': 'أخضر — التحصيل منتظم',
    'Yellow — Some Overdue': 'أصفر — بعض المتأخرات',
    'Red — Significant Overdue': 'أحمر — متأخرات كبيرة',
    'Green — Subcontractors Under Control': 'أخضر — المقاولون تحت السيطرة',
    'Yellow — Some Risk': 'أصفر — بعض المخاطر',
    'Red — High Risk': 'أحمر — مخاطر عالية',
    'Green — All Required Documents Present': 'أخضر — كل المستندات موجودة',
    'Yellow — Some Missing': 'أصفر — بعض النواقص',
    'Red — Critical Documents Missing': 'أحمر — مستندات حرجة مفقودة',
    'Green — All Custodies Settled': 'أخضر — كل العهد مسواة',
    'Yellow — Some Overdue': 'أصفر — بعض المتأخرات',
    'Red — Critical Overdue Custodies': 'أحمر — عهد متأخرة حرجة',
    'Recompute': 'إعادة احتساب',
    'No immediate action required.': 'لا حاجة لإجراء فوري.',
    'High Risk': 'مخاطر عالية',
    'Medium Risk': 'مخاطر متوسطة',
    'Low Risk': 'مخاطر منخفضة',

    # ── Contract ──
    'Contract': 'عقد',
    'Contracts': 'العقود',
    'Contract Type': 'نوع العقد',
    'Client Contract': 'عقد عميل',
    'Subcontract': 'عقد مقاول باطن',
    'Supply Agreement': 'اتفاقية توريد',
    'Consultancy Agreement': 'اتفاقية استشارية',
    'Counterparty': 'الطرف الآخر',
    'Financial Terms': 'الشروط المالية',
    'Bonds &amp; Insurance': 'الضمانات والتأمين',
    'Document': 'المستند',
    'Variation Orders': 'الأوامر التغييرية',
    'Variation Order': 'أمر تغييري',
    'Addition (+)': 'إضافة (+)',
    'Deduction (-)': 'خصم (-)',
    'Reason for Change': 'سبب التغيير',
    'Signing Date': 'تاريخ التوقيع',
    'Confirmed': 'مؤكد',
    'Active': 'نشط',
    'Completed': 'مكتمل',
    'Terminated': 'منتهي',
    'Apply': 'تطبيق',
    'Confirm': 'تأكيد',
    'Activate': 'تنشيط',
    'Complete': 'إكمال',
    'Terminate': 'إنهاء',
    'Certificates': 'الشهادات',
    'Applied': 'مطبق',
    'Addition': 'إضافة',
    'Deduction': 'خصم',
}

def _install_view_arabic_translations(env):
    """Inject Arabic translations into ir.ui.view arch_db for view strings.

    Odoo 19 stores view architecture as JSONB:
        arch_db = {"en_US": "<form string=\"...\">...</form>"}

    We regex-replace all string="English" with string="Arabic" using
    the VIEW_STRING_TRANSLATIONS map, and merge ar_001 into arch_db
    using json.dumps for safe JSON serialization.
    """
    _logger.info('Installing Arabic view string translations...')
    cr = env.cr

    def _translate_string(match):
        en = match.group(1)
        ar = VIEW_STRING_TRANSLATIONS.get(en)
        if ar:
            ar_escaped = (ar.replace('&', '&amp;')
                           .replace('<', '&lt;')
                           .replace('>', '&gt;')
                           .replace('"', '&quot;'))
            return 'string="' + ar_escaped + '"'
        return match.group(0)

    cr.execute("""
        SELECT v.id, v.arch_db->>'en_US' AS en_arch, v.name
        FROM ir_ui_view v
        JOIN ir_model_data md ON md.res_id = v.id
            AND md.model = 'ir.ui.view'
        WHERE md.module LIKE 'ff_construction_%'
          AND v.arch_db->>'en_US' IS NOT NULL
        ORDER BY v.name
    """)
    rows = cr.fetchall()
    _logger.info('Found %d ConstructFlow views', len(rows))

    updated = 0
    for view_id, en_arch, vname in rows:
        has_str = any(en_str in en_arch
                      for en_str in VIEW_STRING_TRANSLATIONS)
        if not has_str:
            continue

        ar_arch = re.sub(r'string="([^"]*)"', _translate_string, en_arch)
        if ar_arch == en_arch:
            continue

        ar_json = json.dumps({"ar_001": ar_arch})
        cr.execute("""
            UPDATE ir_ui_view
            SET arch_db = COALESCE(arch_db, '{}'::jsonb) || %s::jsonb
            WHERE id = %s
        """, (ar_json, view_id))
        if cr.rowcount:
            updated += 1

    _logger.info(
        'Arabic view translations installed: %d views updated.', updated
    )


# ──────────────────────────────────────────────────────────
# MENU NAME TRANSLATION MAP
# key: English menu name → Arabic menu name
# Applied via ir.translation table (not arch_db)
# ──────────────────────────────────────────────────────────
MENU_TRANSLATIONS = {
    'Dashboard': 'لوحة القيادة',
    'BOQ & Budget': 'المقايسة والموازنة',
    'BOQ Lines': 'بنود المقايسة',
    'Import BOQ': 'استيراد المقايسة',
    'Site Operations': 'عمليات الموقع',
    'Sites': 'المواقع',
    'Material Requests': 'طلبات المواد',
    'Site Custodies': 'عهد المواقع',
    'Stock Transfers': 'تحويلات مخزنية',
    'Subcontractors': 'المقاولون',
    'Subcontracts': 'عقود المقاولين',
    'Certificates': 'الشهادات',
    'Guarantee Checks': 'شيكات الضمان',
    'Reports': 'التقارير',
    'Project Cost Summary': 'ملخص تكاليف المشروع',
    'BOQ Overrun Lines': 'بنود تجاوز المقايسة',
    'Overrun Alerts': 'تنبيهات التجاوز',
    'Materials Issued to Site': 'المواد المصروفة للموقع',
    'Site Custody Report': 'تقرير عهد الموقع',
    'Subcontractor Certificate Report': 'تقرير شهادات المقاولين',
    'Cost Code Analysis': 'تحليل مراكز التكلفة',
    'Setup': 'الإعدادات',
    'Cost Codes': 'مراكز التكلفة',
    'Document Types': 'أنواع المستندات',
    'Required Document Rules': 'قواعد المستندات المطلوبة',
    'Custody Accounting': 'محاسبة العهد',
    'Custody Settings': 'إعدادات العهد',

    # ── New Menus ──
    'Finance': 'المالية',
    'Client Certificates': 'شهادات العميل',
    'Client Advances': 'الدفعات المقدمة',
    'Retentions': 'التأمينات',
    'Labor': 'العمالة',
    'Equipment': 'المعدات',
    'Monitoring': 'المراقبة',
    'Flow Audits': 'تدقيقات التدفق',
    'Contracts': 'العقود',
    'Variation Orders': 'الأوامر التغييرية',
}


def _install_menu_arabic_translations(env):
    """Inject Arabic translations for menu names via JSONB on ir.ui.menu.name.

    In Odoo 19, menu name is a JSONB field: {"en_US": "Finance"}.
    We merge ar_001 into it: {"en_US": "Finance", "ar_001": "المالية"}.
    There is no ir.translation table in Odoo 19.
    """
    _logger.info('Installing Arabic menu name translations...')
    cr = env.cr
    updated = 0
    for en_name, ar_name in MENU_TRANSLATIONS.items():
        cr.execute("""
            UPDATE ir_ui_menu
            SET name = COALESCE(name, jsonb_build_object('en_US', %s))
                       || jsonb_build_object('ar_001', %s)
            WHERE name->>'en_US' = %s
              AND (name->>'ar_001' IS NULL OR name->>'ar_001' != %s)
        """, (en_name, ar_name, en_name, ar_name))
        if cr.rowcount:
            updated += 1
    _logger.info('Arabic menu translations installed: %d menus updated.', updated)


# ──────────────────────────────────────────────────────────
# SELECTION VALUE TRANSLATION MAP
# key: (model_name, field_name, selection_value) → Arabic label
# ──────────────────────────────────────────────────────────
SELECTION_TRANSLATIONS = {
    # project.project construction_state statusbar
    ('project.project', 'construction_state', 'draft'): 'مسودة',
    ('project.project', 'construction_state', 'active'): 'نشط',
    ('project.project', 'construction_state', 'suspended'): 'معلق',
    ('project.project', 'construction_state', 'completed'): 'مكتمل',
    ('project.project', 'construction_state', 'closed'): 'مغلق',

    # construction.boq.line state
    ('construction.boq.line', 'state', 'draft'): 'مسودة',
    ('construction.boq.line', 'state', 'approved'): 'معتمد',
    ('construction.boq.line', 'state', 'locked'): 'مقفل',
    ('construction.boq.line', 'state', 'closed'): 'مغلق',

    # construction.material.request state
    ('construction.material.request', 'state', 'draft'): 'مسودة',
    ('construction.material.request', 'state', 'submitted'): 'مقدم',
    ('construction.material.request', 'state', 'approved'): 'معتمد',
    ('construction.material.request', 'state', 'issued'): 'مصروف',
    ('construction.material.request', 'state', 'cancelled'): 'ملغي',
    ('construction.material.request', 'state', 'rejected'): 'مرفوض',

    # construction.site.custody state
    ('construction.site.custody', 'state', 'draft'): 'مسودة',
    ('construction.site.custody', 'state', 'submitted'): 'مقدم',
    ('construction.site.custody', 'state', 'approved'): 'معتمد',
    ('construction.site.custody', 'state', 'partially_settled'): 'مسوى جزئياً',
    ('construction.site.custody', 'state', 'settled'): 'مسوى',
    ('construction.site.custody', 'state', 'cancelled'): 'ملغي',
    ('construction.site.custody', 'state', 'rejected'): 'مرفوض',

    # construction.subcontract state
    ('construction.subcontract', 'state', 'draft'): 'مسودة',
    ('construction.subcontract', 'state', 'active'): 'نشط',
    ('construction.subcontract', 'state', 'suspended'): 'معلق',
    ('construction.subcontract', 'state', 'closed'): 'مغلق',
    ('construction.subcontract', 'state', 'cancelled'): 'ملغي',

    # construction.subcontract.certificate state
    ('construction.subcontract.certificate', 'state', 'draft'): 'مسودة',
    ('construction.subcontract.certificate', 'state', 'submitted'): 'مقدم',
    ('construction.subcontract.certificate', 'state', 'engineer_approved'): 'معتمد مهندس',
    ('construction.subcontract.certificate', 'state', 'accountant_reviewed'): 'مراجع محاسبياً',
    ('construction.subcontract.certificate', 'state', 'approved'): 'معتمد',
    ('construction.subcontract.certificate', 'state', 'billed'): 'مفوتر',
    ('construction.subcontract.certificate', 'state', 'cancelled'): 'ملغي',
    ('construction.subcontract.certificate', 'state', 'rejected'): 'مرفوض',

    # construction.cost.code cost_type
    ('construction.cost.code', 'cost_type', 'material'): 'مواد',
    ('construction.cost.code', 'cost_type', 'labor'): 'عمالة',
    ('construction.cost.code', 'cost_type', 'equipment'): 'معدات',
    ('construction.cost.code', 'cost_type', 'subcontractor'): 'مقاول',
    ('construction.cost.code', 'cost_type', 'site_expense'): 'مصاريف موقع',
    ('construction.cost.code', 'cost_type', 'overhead'): 'مصاريف غير مباشرة',
    ('construction.cost.code', 'cost_type', 'other'): 'أخرى',

    # ── Missing selection values ──

    # project.project budget_control_policy
    ('project.project', 'budget_control_policy', 'no_control'): 'بدون تحكم',
    ('project.project', 'budget_control_policy', 'warning_only'): 'تحذير فقط',
    ('project.project', 'budget_control_policy', 'block_over_budget'): 'منع تجاوز الميزانية',
    ('project.project', 'budget_control_policy', 'manager_approval'): 'موافقة المدير',

    # construction.subcontract — missing states
    ('construction.subcontract', 'state', 'approved'): 'معتمد',

    # construction.subcontract.certificate — missing states
    ('construction.subcontract.certificate', 'state', 'accountant_review'): 'مراجعة المحاسب',
    ('construction.subcontract.certificate', 'state', 'paid'): 'مدفوع',

    # construction.site.custody — missing states
    ('construction.site.custody', 'state', 'paid'): 'مدفوع',
    ('construction.site.custody', 'state', 'overdue'): 'متأخر',

    # construction.material.request — missing states
    ('construction.material.request', 'state', 'partially_issued'): 'مصروف جزئياً',

    # construction.variation.order — ENTIRE state
    ('construction.variation.order', 'state', 'draft'): 'مسودة',
    ('construction.variation.order', 'state', 'submitted'): 'مقدم',
    ('construction.variation.order', 'state', 'approved'): 'معتمد',
    ('construction.variation.order', 'state', 'applied'): 'مطبق',
    ('construction.variation.order', 'state', 'rejected'): 'مرفوض',
    ('construction.variation.order', 'state', 'cancelled'): 'ملغي',

    # construction.variation.order vo_type
    ('construction.variation.order', 'vo_type', 'addition'): 'إضافة',
    ('construction.variation.order', 'vo_type', 'deduction'): 'خصم',

    # construction.guarantee.check state
    ('construction.guarantee.check', 'state', 'draft'): 'مسودة',
    ('construction.guarantee.check', 'state', 'active'): 'نشط',
    ('construction.guarantee.check', 'state', 'expired'): 'منتهي',
    ('construction.guarantee.check', 'state', 'returned'): 'مرتجع',
    ('construction.guarantee.check', 'state', 'cashed'): 'مصروف',
    ('construction.guarantee.check', 'state', 'cancelled'): 'ملغي',

    # construction.site.custody.settlement.line state
    ('construction.site.custody.settlement.line', 'state', 'draft'): 'مسودة',
    ('construction.site.custody.settlement.line', 'state', 'submitted'): 'مقدم',
    ('construction.site.custody.settlement.line', 'state', 'approved'): 'معتمد',
    ('construction.site.custody.settlement.line', 'state', 'rejected'): 'مرفوض',

    # construction.boq.line product_type
    ('construction.boq.line', 'product_type', 'consu'): 'بضاعة',
    ('construction.boq.line', 'product_type', 'service'): 'خدمة',
    ('construction.boq.line', 'product_type', 'combo'): 'مركب',

    # construction.material.request.line budget_status
    ('construction.material.request.line', 'budget_status', 'ok'): 'سليم',
    ('construction.material.request.line', 'budget_status', 'warning'): 'تحذير',
    ('construction.material.request.line', 'budget_status', 'over_budget'): 'تجاوز الميزانية',
    ('construction.material.request.line', 'budget_status', 'manager_approval'): 'موافقة المدير',

    # construction.document.type required_for
    ('construction.document.type', 'required_for', 'boq'): 'المقايسة',
    ('construction.document.type', 'required_for', 'material_request'): 'طلب المواد',
    ('construction.document.type', 'required_for', 'custody_settlement'): 'تسوية العهدة',
    ('construction.document.type', 'required_for', 'subcontractor_certificate'): 'شهادة المقاول',
    ('construction.document.type', 'required_for', 'variation'): 'أمر تغيير',
    ('construction.document.type', 'required_for', 'claim'): 'مطالبة',

    # ── New Model Selections ──

    # construction.certificate state
    ('construction.certificate', 'state', 'draft'): 'مسودة',
    ('construction.certificate', 'state', 'submitted'): 'مقدم',
    ('construction.certificate', 'state', 'approved'): 'معتمد',
    ('construction.certificate', 'state', 'invoiced'): 'مفوتر',
    ('construction.certificate', 'state', 'paid'): 'مدفوع',
    ('construction.certificate', 'state', 'rejected'): 'مرفوض',
    ('construction.certificate', 'state', 'cancelled'): 'ملغي',

    # construction.advance state
    ('construction.advance', 'state', 'draft'): 'مسودة',
    ('construction.advance', 'state', 'approved'): 'معتمد',
    ('construction.advance', 'state', 'partially_recovered'): 'مسترد جزئياً',
    ('construction.advance', 'state', 'fully_recovered'): 'مسترد بالكامل',
    ('construction.advance', 'state', 'cancelled'): 'ملغي',

    # construction.retention state
    ('construction.retention', 'state', 'held'): 'محتجز',
    ('construction.retention', 'state', 'released'): 'مفرج عنه',

    # construction.labor trade
    ('construction.labor', 'trade', 'steel_fixer'): 'حداد',
    ('construction.labor', 'trade', 'carpenter'): 'نجار',
    ('construction.labor', 'trade', 'mason'): 'بناء',
    ('construction.labor', 'trade', 'electrician'): 'كهربائي',
    ('construction.labor', 'trade', 'plumber'): 'سباك',
    ('construction.labor', 'trade', 'painter'): 'دهان',
    ('construction.labor', 'trade', 'tiler'): 'بلاط',
    ('construction.labor', 'trade', 'laborer'): 'عامل',
    ('construction.labor', 'trade', 'operator'): 'مشغل معدات',
    ('construction.labor', 'trade', 'other'): 'أخرى',

    # construction.equipment equipment_type
    ('construction.equipment', 'equipment_type', 'owned'): 'مملوكة',
    ('construction.equipment', 'equipment_type', 'rented'): 'مؤجرة',

    # ── construction.flow.auditor health selections ──
    ('construction.flow.auditor', 'budget_health', 'green'): 'أخضر — ضمن الميزانية',
    ('construction.flow.auditor', 'budget_health', 'yellow'): 'أصفر — تحذير ميزانية',
    ('construction.flow.auditor', 'budget_health', 'red'): 'أحمر — تجاوز الميزانية',
    ('construction.flow.auditor', 'schedule_health', 'green'): 'أخضر — على الجدول',
    ('construction.flow.auditor', 'schedule_health', 'yellow'): 'أصفر — تأخير بسيط',
    ('construction.flow.auditor', 'schedule_health', 'red'): 'أحمر — تأخير كبير',
    ('construction.flow.auditor', 'billing_health', 'green'): 'أخضر — فوترة مطابقة',
    ('construction.flow.auditor', 'billing_health', 'yellow'): 'أصفر — نقص فوترة',
    ('construction.flow.auditor', 'billing_health', 'red'): 'أحمر — فجوة فوترة',
    ('construction.flow.auditor', 'collection_health', 'green'): 'أخضر — تحصيل منتظم',
    ('construction.flow.auditor', 'collection_health', 'yellow'): 'أصفر — بعض المتأخرات',
    ('construction.flow.auditor', 'collection_health', 'red'): 'أحمر — متأخرات كبيرة',
    ('construction.flow.auditor', 'subcontractor_health', 'green'): 'أخضر — تحت السيطرة',
    ('construction.flow.auditor', 'subcontractor_health', 'yellow'): 'أصفر — بعض المخاطر',
    ('construction.flow.auditor', 'subcontractor_health', 'red'): 'أحمر — مخاطر عالية',
    ('construction.flow.auditor', 'document_health', 'green'): 'أخضر — مستندات كاملة',
    ('construction.flow.auditor', 'document_health', 'yellow'): 'أصفر — بعض النواقص',
    ('construction.flow.auditor', 'document_health', 'red'): 'أحمر — مستندات ناقصة',
    ('construction.flow.auditor', 'custody_health', 'green'): 'أخضر — عهد مسواة',
    ('construction.flow.auditor', 'custody_health', 'yellow'): 'أصفر — بعض المتأخرات',
    ('construction.flow.auditor', 'custody_health', 'red'): 'أحمر — عهد حرجة',
    ('construction.flow.auditor', 'overall_risk_level', 'green'): 'مخاطر منخفضة',
    ('construction.flow.auditor', 'overall_risk_level', 'yellow'): 'مخاطر متوسطة',
    ('construction.flow.auditor', 'overall_risk_level', 'red'): 'مخاطر عالية',

    # ── construction.contract state ──
    ('construction.contract', 'state', 'draft'): 'مسودة',
    ('construction.contract', 'state', 'confirmed'): 'مؤكد',
    ('construction.contract', 'state', 'active'): 'نشط',
    ('construction.contract', 'state', 'completed'): 'مكتمل',
    ('construction.contract', 'state', 'terminated'): 'منتهي',
    ('construction.contract', 'state', 'cancelled'): 'ملغي',

    # ── construction.contract contract_type ──
    ('construction.contract', 'contract_type', 'client'): 'عقد عميل',
    ('construction.contract', 'contract_type', 'subcontract'): 'عقد مقاول باطن',
    ('construction.contract', 'contract_type', 'supplier'): 'اتفاقية توريد',
    ('construction.contract', 'contract_type', 'consultant'): 'اتفاقية استشارية',

    # ── construction.contract.variation.order state ──
    ('construction.contract.variation.order', 'state', 'draft'): 'مسودة',
    ('construction.contract.variation.order', 'state', 'submitted'): 'مقدم',
    ('construction.contract.variation.order', 'state', 'approved'): 'معتمد',
    ('construction.contract.variation.order', 'state', 'applied'): 'مطبق',
    ('construction.contract.variation.order', 'state', 'rejected'): 'مرفوض',
    ('construction.contract.variation.order', 'state', 'cancelled'): 'ملغي',

    # ── construction.contract.variation.order vo_type ──
    ('construction.contract.variation.order', 'vo_type', 'addition'): 'إضافة',
    ('construction.contract.variation.order', 'vo_type', 'deduction'): 'خصم',
}


def _install_selection_arabic_translations(env):
    """Inject Arabic translations for selection/statusbar values.

    Odoo 19 stores selection value translations in
    ir_model_fields_selection.name JSONB:
        {"en_US": "Draft", "ar_001": "مسودة"}
    """
    _logger.info('Installing Arabic selection translations...')
    cr = env.cr

    updated = 0
    for (model_name, field_name, sel_value), arb_label in \
            SELECTION_TRANSLATIONS.items():
        cr.execute("""
            UPDATE ir_model_fields_selection s
            SET name = s.name || jsonb_build_object('ar_001', %s)
            FROM ir_model_fields f
            WHERE f.id = s.field_id
              AND f.name = %s
              AND f.model = %s
              AND s.value = %s
              AND (s.name->>'ar_001' IS NULL
                   OR s.name->>'ar_001' != %s)
        """, (arb_label, field_name, model_name, sel_value, arb_label))
        if cr.rowcount:
            updated += 1

    _logger.info(
        'Arabic selection translations installed: %d values updated.', updated
    )


def _install_arabic_translations(env):
    """Install Arabic (ar_001) translations for all ConstructFlow fields
    and view strings."""
    _logger.info('Installing Arabic translations for ConstructFlow fields...')

    # ── Phase 1: Field Labels ──
    updated = 0
    for (model_name, field_name), arb_label in FIELD_TRANSLATIONS.items():
        # Get the field record
        field = env['ir.model.fields'].search([
            ('model', '=', model_name),
            ('name', '=', field_name),
        ], limit=1)
        if field:
            # Merge Arabic translation into JSONB field_description
            env.cr.execute("""
                UPDATE ir_model_fields
                SET field_description = field_description || %s::jsonb
                WHERE id = %s
                  AND (field_description->>'ar_001' IS NULL
                       OR field_description->>'ar_001' != %s)
            """, (
                '{"ar_001": "' + arb_label.replace('"', '\\"') + '"}',
                field.id,
                arb_label,
            ))
            if env.cr.rowcount:
                updated += 1

    _logger.info('Arabic translations installed: %d fields updated.', updated)

    # ── Phase 2: View Strings ──
    _install_view_arabic_translations(env)

    # ── Phase 3: Selection/Statusbar Values ──
    _install_selection_arabic_translations(env)

    # ── Phase 4: Menu Names ──
    _install_menu_arabic_translations(env)
