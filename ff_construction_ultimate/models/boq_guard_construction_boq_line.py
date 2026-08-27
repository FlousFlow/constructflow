# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class ConstructionBoqLine(models.Model):
    _name = 'construction.boq.line'
    _check_company_auto = True
    _description = 'BOQ Line'
    _parent_store = True
    _order = 'parent_path, sequence'

    # ═══════════════════════════════════════════════════════════════
    # PRODUCT INTEGRATION (Odoo-native pattern — like sale.order.line)
    # ═══════════════════════════════════════════════════════════════
    product_id = fields.Many2one(
        'product.product', string='Product',
        domain="[('company_id', 'in', [company_id, False])]",
        ondelete='restrict',
        help='Odoo product linked to this BOQ item. The product is the source '
             'of truth for name, UoM, and default prices. Used for purchase '
             'orders, vendor bills, and inventory integration.',
    )

    # --- Fields auto-filled from product (editable override) ---
    name = fields.Char(
        string='Description', required=True,
    )
    uom_id = fields.Many2one(
        'uom.uom', string='Unit of Measure',
        ondelete='restrict',
    )

    # --- Prices: auto-filled from product, editable per-project ---
    unit_sale_price = fields.Monetary(
        string='Unit Sale Price',
        currency_field='currency_id',
    )
    unit_estimated_cost = fields.Monetary(
        string='Unit Estimated Cost',
        currency_field='currency_id',
    )

    # --- Account: auto-filled from product ---
    account_id = fields.Many2one(
        'account.account', string='Expense/Revenue Account',
        domain="[('company_ids', 'in', company_id)]",
        ondelete='restrict',
        help='Expense account for this BOQ item. Auto-populated from the '
             'product, then from the cost code default account.',
    )

    # ═══════════════════════════════════════════════════════════════
    # ═══════════════════════════════════════════════════════════════
    # COMPANY & PROJECT REFERENCE
    # ═══════════════════════════════════════════════════════════════
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
        ondelete='restrict',
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True), ('company_id', '=', company_id)]",
        ondelete='restrict', index=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='project_id.analytic_account_id', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id,
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict',
    )

    # Inverse One2many fields — required for @api.depends triggers
    account_move_line_ids = fields.One2many(
        'account.move.line', 'boq_line_id',
        string='Journal Items',
    )
    stock_move_ids = fields.One2many(
        'stock.move', 'boq_line_id',
        string='Stock Moves',
    )
    purchase_order_line_ids = fields.One2many(
        'purchase.order.line', 'boq_line_id',
        string='Purchase Order Lines',
    )
    subcontract_line_ids = fields.One2many(
        'construction.subcontract.line', 'boq_line_id',
        string='Subcontract Lines',
    )

    # --- Product Type (user-controlled, determines how auto-created product behaves) ---
    product_type = fields.Selection(
        selection=[
            ('consu', 'Goods'),
            ('service', 'Service'),
            ('combo', 'Combo'),
        ],
        string='Product Type',
        default='consu',
        required=True,
        help='Determines the Odoo product type when a product is auto-created '
             'from this BOQ line.\n'
             '- Goods: tangible items that count in inventory.\n'
             '- Service: non-material products.\n'
             '- Combo: a kit assembled from other products.',
    )
    is_storable = fields.Boolean(
        string='Track Inventory',
        default=True,
        help='If checked, the auto-created product will track stock levels. '
             'Only meaningful for Goods and Combo types.',
    )
    billing_route = fields.Selection(
        selection=[
            ('purchase_stock', 'Purchase / Stock'),
            ('direct_service', 'Direct Service Bill'),
        ],
        string='Subcontract Billing Route',
        compute='_compute_billing_route', store=True, readonly=False,
        precompute=True, required=True,
        help='Controls how subcontract certificate lines for this BOQ item are '
             'billed. Purchase / Stock requires a confirmed purchase order and '
             'completed receipt. Direct Service Bill is billed directly from '
             'the subcontract certificate. Split supply-and-install work into '
             'separate material and service BOQ lines.',
    )

    # --- Hierarchy ---
    parent_id = fields.Many2one(
        'construction.boq.line', string='Parent BOQ Line',
        index=True, ondelete='cascade',
    )
    parent_path = fields.Char(
        index=True,
    )
    child_ids = fields.One2many(
        'construction.boq.line', 'parent_id',
        string='Child Items',
    )

    @api.depends('product_type', 'is_storable')
    def _compute_billing_route(self):
        """Provide a safe route for existing and newly imported BOQ lines."""
        for line in self:
            line.billing_route = (
                'purchase_stock'
                if line.product_type in ('consu', 'combo') and line.is_storable
                else 'direct_service'
            )

    def _inverse_billing_route(self):
        """Allow an explicit commercial override on the BOQ item."""
        return

    # --- Item Details ---
    sequence = fields.Integer(
        default=10,
    )
    section = fields.Boolean(
        string='Is Section',
        help='Sections are grouping headers, not cost items.',
    )
    item_code = fields.Char(
        string='Item Code',
    )
    # Autocomplete helper — shows existing codes from all projects for quick fill
    item_code_template_id = fields.Many2one(
        'construction.boq.line', string='Copy from Code',
        domain="[('item_code', '!=', False)]",
        help='Select an existing item code to auto-fill name, UoM, product, etc. '
             'Prices and quantities are NOT copied.',
    )
    description = fields.Text(
        string='Detailed Description',
    )

    # --- Quantities ---
    quantity_contract = fields.Float(
        string='Contract Quantity',
        digits='Product Unit of Measure',
    )
    quantity_revised = fields.Float(
        string='Revised Quantity',
        digits='Product Unit of Measure',
        help='Revised quantity after variations.',
    )
    quantity_done = fields.Float(
        string='Quantity Done',
        digits='Product Unit of Measure',
        compute='_compute_quantity_done', store=True,
    )

    # --- Computed Totals ---
    total_contract_amount = fields.Monetary(
        string='Total Contract Amount',
        currency_field='currency_id',
        compute='_compute_totals', store=True,
    )
    total_estimated_cost = fields.Monetary(
        string='Total Estimated Cost',
        currency_field='currency_id',
        compute='_compute_totals', store=True,
    )
    target_margin_amount = fields.Monetary(
        string='Target Margin',
        currency_field='currency_id',
        compute='_compute_totals', store=True,
    )
    target_margin_percent = fields.Float(
        string='Target Margin %',
        compute='_compute_totals', store=True,
    )

    # --- Actual Costs (by cost type) ---
    actual_material_cost = fields.Monetary(
        string='Actual Material Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )
    actual_subcontractor_cost = fields.Monetary(
        string='Actual Subcontractor Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )
    actual_labor_cost = fields.Monetary(
        string='Actual Labor Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )
    actual_equipment_cost = fields.Monetary(
        string='Actual Equipment Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )
    actual_site_expense_cost = fields.Monetary(
        string='Actual Site Expense Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )
    actual_overhead_cost = fields.Monetary(
        string='Actual Overhead Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )
    actual_total_cost = fields.Monetary(
        string='Actual Total Cost',
        currency_field='currency_id',
        compute='_compute_actual_costs', store=True,
    )

    # --- Committed Costs ---
    committed_purchase_cost = fields.Monetary(
        string='Committed Purchase Cost',
        currency_field='currency_id',
        compute='_compute_committed_costs', store=True,
    )
    committed_subcontractor_cost = fields.Monetary(
        string='Committed Subcontractor Cost',
        currency_field='currency_id',
        compute='_compute_committed_costs', store=True,
    )
    committed_total_cost = fields.Monetary(
        string='Committed Total Cost',
        currency_field='currency_id',
        compute='_compute_committed_costs', store=True,
    )

    # --- Budget Analysis ---
    remaining_budget = fields.Monetary(
        string='Remaining Budget',
        currency_field='currency_id',
        compute='_compute_budget_analysis', store=True,
    )
    cost_variance_amount = fields.Monetary(
        string='Cost Variance',
        currency_field='currency_id',
        compute='_compute_budget_analysis', store=True,
    )
    cost_variance_percent = fields.Float(
        string='Cost Variance %',
        compute='_compute_budget_analysis', store=True,
    )

    # --- Revenue ---
    revenue_recognized = fields.Monetary(
        string='Revenue Recognized',
        currency_field='currency_id',
        compute='_compute_revenue', store=True,
    )
    invoiced_amount = fields.Monetary(
        string='Invoiced Amount',
        currency_field='currency_id',
        compute='_compute_revenue', store=True,
    )
    collected_amount = fields.Monetary(
        string='Collected Amount',
        currency_field='currency_id',
        compute='_compute_revenue', store=True,
    )

    # --- POC Revenue Recognition (Egyptian Construction Standard) ---
    poc_earned_revenue = fields.Monetary(
        string='POC Earned Revenue',
        currency_field='currency_id',
        compute='_compute_poc_revenue', store=True,
        help='Earned revenue based on Physical % Complete × Contract Amount.\n'
             'This is the revenue recognized by the Percentage of Completion method.',
    )
    over_billed_amount = fields.Monetary(
        string='Over-Billed (Liability)',
        currency_field='currency_id',
        compute='_compute_poc_revenue', store=True,
        help='Positive when invoiced exceeds earned revenue (billings in excess of costs/earnings).\n'
             'This is a liability — the client paid for work not yet done.',
    )
    under_billed_amount = fields.Monetary(
        string='Under-Billed (Asset)',
        currency_field='currency_id',
        compute='_compute_poc_revenue', store=True,
        help='Positive when earned revenue exceeds invoiced (costs/earnings in excess of billings).\n'
             'This is an asset — work performed but not yet billed to client.',
    )

    # --- Progress ---
    progress_percent = fields.Float(
        string='Progress %',
        compute='_compute_progress_percent', store=True,
        help='Auto-calculated from quantity_done ÷ quantity_contract. '
             'Can be manually overridden via certificate approval.',
    )

    # --- State ---
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('approved', 'Approved'),
            ('locked', 'Locked'),
            ('closed', 'Closed'),
        ],
        string='State', default='draft', required=True, index=True,
    )

    # --- Audit ---
    notes = fields.Text(
        string='Notes',
    )

    # ==============================
    # ONCHANGE: Smart product type defaults
    # ==============================
    @api.onchange('cost_code_id')
    def _onchange_cost_code_product_type(self):
        """Auto-set product_type and is_storable from cost code when cost code changes."""
        if self.cost_code_id:
            cost_type = self.cost_code_id.cost_type
            if cost_type in ('material', 'equipment'):
                self.product_type = 'consu'
                self.is_storable = True
            elif cost_type in ('subcontractor', 'labor', 'overhead', 'site_expense', 'other'):
                self.product_type = 'service'
                self.is_storable = False

    @api.onchange('product_type')
    def _onchange_product_type_storable(self):
        """Auto-set is_storable when product_type changes."""
        if self.product_type == 'service':
            self.is_storable = False
        elif self.product_type == 'consu':
            self.is_storable = True
        # combo: leave user choice

    @api.onchange('item_code')
    def _onchange_item_code(self):
        """Auto-fill BOQ line from an existing item with the same code (catalog template).
        Copies: name, uom, cost_code, product, account, product_type, is_storable.
        Does NOT copy: sale price, estimated cost, quantity (project-specific)."""
        if self.item_code and self.project_id and not self.name:
            template = self.search([
                ('item_code', '=', self.item_code),
                ('company_id', '=', self.company_id.id or self.env.company.id),
                ('id', '!=', self.id if hasattr(self, 'id') and self.id else 0),
            ], order='id desc', limit=1)
            if template:
                self.name = template.name
                if template.uom_id:
                    self.uom_id = template.uom_id
                if template.cost_code_id:
                    self.cost_code_id = template.cost_code_id
                if template.product_id:
                    self.product_id = template.product_id
                if template.account_id:
                    self.account_id = template.account_id
                self.product_type = template.product_type
                self.is_storable = template.is_storable
                self.description = template.description

    @api.onchange('item_code_template_id')
    def _onchange_item_code_template_id(self):
        """When user picks a template from the autocomplete dropdown,
        set item_code and auto-fill from the template."""
        if self.item_code_template_id:
            template = self.item_code_template_id
            self.item_code = template.item_code
            self.name = template.name
            if template.uom_id:
                self.uom_id = template.uom_id
            if template.cost_code_id:
                self.cost_code_id = template.cost_code_id
            if template.product_id:
                self.product_id = template.product_id
            if template.account_id:
                self.account_id = template.account_id
            self.product_type = template.product_type
            self.is_storable = template.is_storable

    @api.constrains('item_code', 'project_id')
    def _check_unique_boq_item(self):
        for rec in self:
            if rec.item_code:
                duplicate = self.search([
                    ('item_code', '=', rec.item_code),
                    ('project_id', '=', rec.project_id.id),
                    ('id', '!=', rec.id),
                ], limit=1)
                if duplicate:
                    raise ValidationError(
                        _('BOQ item code "%(code)s" is already used in this project.',
                          code=rec.item_code)
                    )

    # ==============================
    # HELPER: effective quantity
    # ==============================
    def _effective_quantity(self):
        """Return revised quantity if explicitly set, otherwise contract quantity."""
        self.ensure_one()
        if self.quantity_revised:
            return self.quantity_revised
        return self.quantity_contract

    # ==============================
    # COMPUTED: Totals
    # ==============================
    @api.depends('quantity_contract', 'quantity_revised',
                 'unit_sale_price', 'unit_estimated_cost')
    def _compute_totals(self):
        for line in self:
            qty = line._effective_quantity()
            line.total_contract_amount = qty * line.unit_sale_price
            line.total_estimated_cost = qty * line.unit_estimated_cost
            line.target_margin_amount = (
                line.total_contract_amount - line.total_estimated_cost
            )
            if line.total_contract_amount:
                line.target_margin_percent = (
                    line.target_margin_amount / line.total_contract_amount
                )
            else:
                line.target_margin_percent = 0.0

    # ==============================
    # COMPUTED: Actual Costs
    # ==============================
    @api.depends('total_estimated_cost', 'project_id',
                 'account_move_line_ids.debit', 'account_move_line_ids.credit',
                 'account_move_line_ids.move_id.state')
    def _compute_actual_costs(self):
        """Compute posted accounting costs plus actual site consumption once."""
        cost_fields = {
            'material': 'actual_material_cost',
            'subcontractor': 'actual_subcontractor_cost',
            'labor': 'actual_labor_cost',
            'equipment': 'actual_equipment_cost',
            'site_expense': 'actual_site_expense_cost',
            'overhead': 'actual_overhead_cost',
        }
        amounts = {
            line.id: {field: 0.0 for field in cost_fields.values()}
            for line in self if isinstance(line.id, int)
        }
        for line in self:
            for field in cost_fields.values():
                line[field] = 0.0
            line.actual_total_cost = 0.0
        if not amounts:
            return
        self.env['account.move.line'].flush_model([
            'boq_line_id', 'debit', 'credit', 'move_id', 'account_id',
            'cost_code_id',
        ])
        self.env['account.move'].flush_model(['state', 'move_type'])
        self.env['stock.move'].flush_model([
            'boq_line_id', 'state', 'material_issue_line_id', 'value',
            'location_id', 'location_dest_id',
        ])
        line_ids = tuple(amounts)
        # Project expense entries explicitly allocated to this BOQ.
        # Odoo 19 stock valuation entries do not carry this custom BOQ link;
        # site consumption is valued separately from stock.move.value below.
        self.env.cr.execute("""
            SELECT aml.boq_line_id,
                   COALESCE(SUM(aml.debit - aml.credit), 0) AS amount,
                   COALESCE(ccc.cost_type, 'overhead') AS cost_type
              FROM account_move_line aml
              JOIN account_move am ON am.id = aml.move_id
              JOIN account_account aa ON aa.id = aml.account_id
         LEFT JOIN construction_cost_code ccc ON ccc.id = aml.cost_code_id
             WHERE aml.boq_line_id IN %s
               AND am.state = 'posted'
               AND aa.account_type IN
                   ('expense', 'expense_depreciation', 'cost_of_revenue')
          GROUP BY aml.boq_line_id, COALESCE(ccc.cost_type, 'overhead')
        """, (line_ids,))
        for row in self.env.cr.dictfetchall():
            field = cost_fields.get(row['cost_type'], 'actual_overhead_cost')
            amounts[row['boq_line_id']][field] += abs(row['amount'])

        # Odoo 19 stores the valued amount on stock.move itself. Only material
        # issue moves crossing an internal/production boundary are project cost.
        self.env.cr.execute("""
            SELECT sm.boq_line_id,
                   COALESCE(SUM(
                       CASE
                         WHEN dest.usage = 'production' THEN ABS(sm.value)
                         WHEN src.usage = 'production' THEN -ABS(sm.value)
                         ELSE 0
                       END
                   ), 0) AS amount
              FROM stock_move sm
              JOIN stock_location src ON src.id = sm.location_id
              JOIN stock_location dest ON dest.id = sm.location_dest_id
             WHERE sm.boq_line_id IN %s
               AND sm.state = 'done'
               AND sm.material_issue_line_id IS NOT NULL
               AND (
                    (src.usage = 'internal' AND dest.usage = 'production')
                 OR (src.usage = 'production' AND dest.usage = 'internal')
               )
          GROUP BY sm.boq_line_id
        """, (line_ids,))
        for row in self.env.cr.dictfetchall():
            amounts[row['boq_line_id']]['actual_material_cost'] += row['amount']

        for line in self:
            values = amounts.get(line.id, {})
            for field in cost_fields.values():
                line[field] = values.get(field, 0.0)
            line.actual_total_cost = sum(values.values())

    # ==============================
    # COMPUTED: Committed Costs
    # ==============================
    @api.depends('total_estimated_cost', 'project_id',
                 'purchase_order_line_ids.price_subtotal',
                 'purchase_order_line_ids.order_id.state',
                 'subcontract_line_ids.subtotal',
                 'subcontract_line_ids.amount_certified',
                 'subcontract_line_ids.subcontract_id.state')
    def _compute_committed_costs(self):
        """
        A commitment remains open until the same economic value becomes actual.
        Purchase/stock subcontract lines are represented by their PO only.
        """
        for line in self:
            line.committed_purchase_cost = 0.0
            line.committed_subcontractor_cost = 0.0

        if not self.ids:
            return
        self.env['purchase.order.line'].flush_model([
            'boq_line_id', 'price_subtotal', 'order_id',
        ])
        self.env['account.move.line'].flush_model([
            'purchase_line_id', 'debit', 'credit', 'move_id', 'account_id',
        ])
        self.env['account.move'].flush_model(['state', 'move_type'])

        # Purchase commitment less posted direct expense and valued consumption.
        self.env.cr.execute("""
            WITH purchase_amount AS (
                SELECT pol.boq_line_id, SUM(pol.price_subtotal) AS amount
                  FROM purchase_order_line pol
                  JOIN purchase_order po ON po.id = pol.order_id
                 WHERE pol.boq_line_id IN %s
                   AND po.state IN ('purchase', 'done')
              GROUP BY pol.boq_line_id
            ), expense_by_boq AS (
                SELECT aml.boq_line_id,
                       ABS(SUM(aml.debit - aml.credit)) AS amount
                  FROM account_move_line aml
                  JOIN account_move am ON am.id = aml.move_id
                  JOIN account_account aa ON aa.id = aml.account_id
                 WHERE aml.boq_line_id IN %s
                   AND am.state = 'posted'
                   AND aa.account_type IN
                       ('expense', 'expense_depreciation', 'cost_of_revenue')
              GROUP BY aml.boq_line_id
            ), consumption AS (
                SELECT sm.boq_line_id,
                       SUM(CASE
                           WHEN dest.usage = 'production' THEN ABS(sm.value)
                           WHEN src.usage = 'production' THEN -ABS(sm.value)
                           ELSE 0 END) AS amount
                  FROM stock_move sm
                  JOIN stock_location src ON src.id = sm.location_id
                  JOIN stock_location dest ON dest.id = sm.location_dest_id
                 WHERE sm.boq_line_id IN %s
                   AND sm.state = 'done'
                   AND sm.material_issue_line_id IS NOT NULL
              GROUP BY sm.boq_line_id
            )
            SELECT pa.boq_line_id,
                   GREATEST(pa.amount
                            - COALESCE(eb.amount, 0)
                            - COALESCE(c.amount, 0), 0) AS amount
              FROM purchase_amount pa
         LEFT JOIN expense_by_boq eb ON eb.boq_line_id = pa.boq_line_id
         LEFT JOIN consumption c ON c.boq_line_id = pa.boq_line_id
        """, (tuple(self.ids), tuple(self.ids), tuple(self.ids)))
        for row in self.env.cr.dictfetchall():
            line = self.browse(row['boq_line_id'])
            if row['amount'] > 0:
                line.committed_purchase_cost = row['amount']

        # Only direct-service subcontracts belong here. Purchase/stock lines
        # already exist in the purchase commitment above.
        # Guard: subcontractor module may not be installed yet
        self.env.cr.execute("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables
                WHERE table_name = 'construction_subcontract_line'
            )
        """)
        if not self.env.cr.fetchone()[0]:
            for line in self:
                line.committed_total_cost = line.committed_purchase_cost
            return

        self.env.cr.execute("""
            WITH billed AS (
                SELECT sccl.subcontract_line_id,
                       SUM(sccl.current_amount) AS amount
                  FROM construction_subcontract_certificate_line sccl
                  JOIN construction_subcontract_certificate scc
                    ON scc.id = sccl.certificate_id
                  JOIN account_move am ON am.id = scc.vendor_bill_id
                 WHERE scc.state IN ('billed', 'paid')
                   AND am.state = 'posted'
              GROUP BY sccl.subcontract_line_id
            )
            SELECT scl.boq_line_id,
                   COALESCE(SUM(GREATEST(
                       scl.subtotal - COALESCE(b.amount, 0), 0)), 0) AS amount
              FROM construction_subcontract_line scl
              JOIN construction_subcontract cs ON cs.id = scl.subcontract_id
         LEFT JOIN billed b ON b.subcontract_line_id = scl.id
             WHERE scl.boq_line_id IN %s
               AND cs.state IN ('approved', 'active')
               AND COALESCE(scl.billing_route, 'direct_service') != 'purchase_stock'
          GROUP BY scl.boq_line_id
        """, (tuple(self.ids),))
        for row in self.env.cr.dictfetchall():
            line = self.browse(row['boq_line_id'])
            if row['amount'] > 0:
                line.committed_subcontractor_cost = row['amount']

        for line in self:
            line.committed_total_cost = (
                line.committed_purchase_cost + line.committed_subcontractor_cost
            )

    # ==============================
    # COMPUTED: Budget Analysis
    # ==============================
    @api.depends('total_estimated_cost', 'actual_total_cost',
                 'committed_total_cost')
    def _compute_budget_analysis(self):
        for line in self:
            line.remaining_budget = (
                line.total_estimated_cost
                - line.actual_total_cost
                - line.committed_total_cost
            )
            line.cost_variance_amount = (
                line.total_estimated_cost - line.actual_total_cost
            )
            if line.total_estimated_cost:
                line.cost_variance_percent = (
                    line.cost_variance_amount / line.total_estimated_cost
                )
            else:
                line.cost_variance_percent = 0.0

    # ==============================
    # COMPUTED: Revenue & POC Recognition
    # ==============================
    @api.depends('total_contract_amount', 'project_id',
                 'account_move_line_ids.debit', 'account_move_line_ids.credit',
                 'account_move_line_ids.move_id.state',
                 'account_move_line_ids.move_id.move_type',
                 'account_move_line_ids.move_id.amount_total_signed',
                 'account_move_line_ids.move_id.amount_residual_signed')
    def _compute_revenue(self):
        for line in self:
            line.revenue_recognized = 0.0
            line.invoiced_amount = 0.0
            line.collected_amount = 0.0

        if not self.ids:
            return

        self.env.cr.execute("""
            SELECT aml.boq_line_id,
                   COALESCE(SUM(CASE WHEN am.move_type IN ('out_invoice', 'out_refund')
                                THEN aml.credit - aml.debit ELSE 0 END), 0) AS invoiced,
                   COALESCE(SUM(CASE WHEN am.move_type IN ('out_invoice', 'out_refund')
                                AND ABS(am.amount_total_signed) > 0
                                THEN (aml.credit - aml.debit)
                                     * (1 - LEAST(1, ABS(am.amount_residual_signed)
                                                     / ABS(am.amount_total_signed)))
                                ELSE 0 END), 0) AS collected
            FROM account_move_line aml
            JOIN account_move am ON am.id = aml.move_id
            WHERE aml.boq_line_id IN %s
              AND am.state = 'posted'
            GROUP BY aml.boq_line_id
        """, (tuple(self.ids),))
        for row in self.env.cr.dictfetchall():
            line = self.browse(row['boq_line_id'])
            line.invoiced_amount = abs(row['invoiced'])
            line.collected_amount = abs(row['collected'])
            line.revenue_recognized = abs(row['invoiced'])

    @api.depends('progress_percent', 'total_contract_amount',
                 'invoiced_amount', 'collected_amount')
    def _compute_poc_revenue(self):
        """Calculate POC-based earned revenue and over/under billing.
        
        Egyptian Construction Accounting (IAS 11 / IFRS 15):
        - POC Earned Revenue = Progress% × Contract Amount
        - Over-Billed = Invoiced > Earned → Liability (billings ahead of work)
        - Under-Billed = Earned > Invoiced → Asset (work ahead of billings)
        """
        for line in self:
            if line.section:
                line.poc_earned_revenue = 0.0
                line.over_billed_amount = 0.0
                line.under_billed_amount = 0.0
                continue

            # progress_percent is stored as an Odoo ratio (0.0 .. 1.0).
            earned = line.progress_percent * line.total_contract_amount
            line.poc_earned_revenue = earned

            billed = line.invoiced_amount
            if billed > earned:
                line.over_billed_amount = billed - earned
                line.under_billed_amount = 0.0
            elif earned > billed:
                line.over_billed_amount = 0.0
                line.under_billed_amount = earned - billed
            else:
                line.over_billed_amount = 0.0
                line.under_billed_amount = 0.0

    # ==============================
    # COMPUTED: Quantity Done
    # ==============================
    @api.depends('project_id', 'subcontract_line_ids.quantity_certified',
                 'subcontract_line_ids.subcontract_id.state',
                 'certificate_line_ids.cumulative_qty',
                 'certificate_line_ids.certificate_id.state')
    def _compute_quantity_done(self):
        for line in self:
            line.quantity_done = 0.0
        if not self.ids:
            return
        self.env['construction.certificate'].flush_model(['state'])
        self.env['construction.certificate.line'].flush_model([
            'certificate_id', 'boq_line_id', 'current_qty',
        ])
        # Financial progress belongs to the client-approved certificate.
        self.env.cr.execute("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables
                WHERE table_name = 'construction_certificate_line'
            )
        """)
        if not self.env.cr.fetchone()[0]:
            return
        self.env.cr.execute("""
            SELECT ccl.boq_line_id,
                   COALESCE(SUM(ccl.current_qty), 0) AS qty
              FROM construction_certificate_line ccl
              JOIN construction_certificate cc ON cc.id = ccl.certificate_id
             WHERE ccl.boq_line_id IN %s
               AND cc.state IN ('approved', 'invoiced', 'paid')
          GROUP BY ccl.boq_line_id
        """, (tuple(self.ids),))
        for row in self.env.cr.dictfetchall():
            line = self.browse(row['boq_line_id'])
            line.quantity_done = row['qty']

    # ==============================
    # COMPUTED: Progress Percentage
    # ==============================
    @api.depends('quantity_done', 'quantity_contract', 'quantity_revised')
    def _compute_progress_percent(self):
        for line in self:
            if line.section:
                line.progress_percent = 0.0
                continue
            qty = line._effective_quantity()
            if qty > 0 and line.quantity_done:
                line.progress_percent = line.quantity_done / qty  # 0-1 range
            else:
                line.progress_percent = 0.0

    # ==============================
    # BUDGET CHECK
    # ==============================
    def check_budget(self, amount):
        """
        Check if adding `amount` to this BOQ line exceeds the budget.
        Reads project's budget_control_policy and budget_tolerance_percent.

        Returns:
            (allowed: bool, status: str, message: str)
        """
        self.ensure_one()
        project = self.project_id
        if not project or not self.total_estimated_cost:
            return (True, 'ok', '')

        policy = project.budget_control_policy or 'warning_only'
        tolerance = project.budget_tolerance_percent or 0.0
        used = self.actual_total_cost + self.committed_total_cost + amount
        limit = self.total_estimated_cost * (1 + tolerance / 100.0)

        if used <= self.total_estimated_cost:
            return (True, 'ok', '')

        over_amount = used - self.total_estimated_cost

        if used <= limit:
            msg = _(
                '⚠️ Item "%(item)s" exceeded estimate by %(over)s (within tolerance %(tol)s%%) — Total used: %(used)s',
                item=self.name, over=over_amount, tol=tolerance, used=used,
            )
            return (True, 'warning', msg)

        msg = _(
            '🛑 Item "%(item)s" exceeded budget by %(over)s (tolerance %(tol)s%%) — Total used: %(used)s of %(est)s',
            item=self.name, over=over_amount, tol=tolerance,
            used=used, est=self.total_estimated_cost,
        )

        if policy == 'no_control':
            return (True, 'over_budget', msg)
        elif policy == 'warning_only':
            return (True, 'over_budget', msg)
        elif policy == 'manager_approval':
            return (True, 'manager_approval', msg)
        elif policy == 'block_over_budget':
            return (False, 'blocked', msg)
        return (True, 'over_budget', msg)

    # ==============================
    # CRUD — Auto-create product from BOQ line
    # ==============================
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._compute_product_type_from_cost_code(vals)
            self._ensure_product_from_vals(vals)
        return super().create(vals_list)

    def _compute_product_type_from_cost_code(self, vals):
        """Derive product_type and is_storable from cost_code if not explicitly set."""
        # Only auto-compute if user didn't explicitly set product_type
        if 'product_type' not in vals:
            cost_code_id = vals.get('cost_code_id')
            if cost_code_id:
                cost_code = self.env['construction.cost.code'].browse(cost_code_id)
                if cost_code.cost_type in ('material', 'equipment'):
                    vals['product_type'] = 'consu'
                    vals['is_storable'] = vals.get('is_storable', True)
                else:
                    vals['product_type'] = 'service'
                    vals['is_storable'] = vals.get('is_storable', False)

    def write(self, vals):
        # Auto-create product only when relevant fields change (not state/sequence/etc.)
        _product_relevant_fields = {'name', 'uom_id', 'product_type', 'is_storable',
                                    'cost_code_id', 'unit_sale_price', 'unit_estimated_cost',
                                    'account_id', 'company_id'}
        should_ensure = any(f in vals for f in _product_relevant_fields)
        if should_ensure and not vals.get('product_id') and not vals.get('section'):
            for rec in self:
                if not rec.product_id and not rec.section and rec.name:
                    rec._ensure_product_from_vals(vals)
        result = super().write(vals)
        # Invalidate project completion when progress or costs change
        _completion_fields = {'progress_percent', 'quantity_contract',
                              'unit_sale_price', 'unit_estimated_cost',
                              'actual_labor_cost', 'actual_material_cost',
                              'actual_subcontractor_cost', 'actual_equipment_cost',
                              'invoiced_amount', 'committed_total_cost'}
        if any(f in vals for f in _completion_fields):
            projects = self.mapped('project_id')
            if projects:
                project_ids = [p.id for p in projects if p.id]
                if project_ids:
                    self.env.add_to_compute(projects._fields['completion_percent'], projects)
                    self.env.add_to_compute(projects._fields['total_boq_contract_amount'], projects)
                    self.env.add_to_compute(projects._fields['total_boq_estimated_cost'], projects)
                    self.env.add_to_compute(projects._fields['total_boq_actual_cost'], projects)
                    self.env.add_to_compute(projects._fields['total_boq_committed_cost'], projects)
                    self.env.add_to_compute(projects._fields['total_boq_remaining_budget'], projects)
        return result

    def _ensure_product_from_vals(self, vals):
        """Auto-create/link an Odoo product if BOQ line saved without one."""
        name = vals.get('name', getattr(self, 'name', '') if self else '')
        product_id = vals.get('product_id', getattr(self, 'product_id', False) if self else False)
        section = vals.get('section', getattr(self, 'section', False) if self else False)

        if product_id or section or not name:
            return

        Product = self.env['product.product'].with_company(self.company_id or self.env.company)

        # --- Sanitize values: always resolve to integer IDs, never pass recordsets ---
        def _int_id(value):
            """Return integer ID from value (id, recordset, or False)."""
            if not value:
                return False
            if isinstance(value, int):
                return value
            if hasattr(value, 'id'):
                return value.id
            return False

        company_id = _int_id(vals.get('company_id',
                            getattr(self, 'company_id', False) if self else False))

        # Look for existing product
        existing = Product.search([
            ('name', '=', name),
            '|', ('company_id', '=', company_id), ('company_id', '=', False),
        ], limit=1)
        if existing:
            vals['product_id'] = existing.id
            return

        # Use the BOQ line's own product_type and is_storable (user-controlled)
        product_type = vals.get('product_type', 'consu') or 'consu'
        # combo products can't be auto-created (they need components); fall back to consu
        if product_type == 'combo':
            product_type = 'consu'
        is_storable = vals.get('is_storable', True)

        uom_id = _int_id(vals.get('uom_id',
                         getattr(self, 'uom_id', False) if self else False)) \
            or self.env.ref('uom.product_uom_unit').id
        price = vals.get('unit_sale_price', getattr(self, 'unit_sale_price', 0) if self else 0) or 0
        cost = vals.get('unit_estimated_cost', getattr(self, 'unit_estimated_cost', 0) if self else 0) or 0
        account_id = _int_id(vals.get('account_id',
                             getattr(self, 'account_id', False) if self else False))

        product = Product.create({
            'name': name,
            'type': product_type,
            'uom_id': uom_id,
            'list_price': price,
            'standard_price': cost,
            'property_account_expense_id': account_id if account_id else False,
            'company_id': company_id,
            'purchase_ok': True,
            'sale_ok': False,
            'active': True,
        })
        vals['product_id'] = product.id

    # ==============================
    # PUBLIC: Force refresh all SQL-based computed fields
    # ==============================
    def action_refresh_costs(self):
        """Manually refresh actual costs, committed costs, revenue, and QTY done.

        Directly calls the SQL-based compute methods and marks fields as
        modified so the ORM writes updated values to the database.
        Useful after posting vendor bills, stock moves, or subcontract
        certificates.
        """
        # Clear cached values to force fresh SQL queries
        self.invalidate_recordset([
            'actual_material_cost', 'actual_subcontractor_cost',
            'actual_labor_cost', 'actual_equipment_cost',
            'actual_site_expense_cost', 'actual_overhead_cost',
            'actual_total_cost', 'committed_purchase_cost',
            'committed_subcontractor_cost', 'committed_total_cost',
            'revenue_recognized', 'invoiced_amount', 'collected_amount',
            'quantity_done',
        ])
        # Run compute methods directly
        self._compute_actual_costs()
        self._compute_committed_costs()
        self._compute_revenue()
        self._compute_quantity_done()
        # Mark fields as modified so ORM persists new values
        self.modified([
            'actual_material_cost', 'actual_subcontractor_cost',
            'actual_labor_cost', 'actual_equipment_cost',
            'actual_site_expense_cost', 'actual_overhead_cost',
            'actual_total_cost', 'committed_purchase_cost',
            'committed_subcontractor_cost', 'committed_total_cost',
            'revenue_recognized', 'invoiced_amount', 'collected_amount',
            'quantity_done',
        ])
        return True

    # ==============================
    # ACTIONS
    # ==============================
    def action_approve(self):
        for line in self:
            if line.state != 'draft':
                raise UserError(_('Only draft BOQ lines can be approved.'))
            line.state = 'approved'
        return True

    def action_lock(self):
        for line in self:
            if line.state not in ('draft', 'approved'):
                raise UserError(_('Only draft or approved BOQ lines can be locked.'))
            line.state = 'locked'
        return True

    def action_close(self):
        for line in self:
            if line.state == 'closed':
                raise UserError(_('BOQ line "%(line)s" is already closed.', line=line.name))
            if line.state == 'draft':
                raise UserError(_('Cannot close draft BOQ line "%(line)s". Approve it first.', line=line.name))
            line.state = 'closed'
        return True

    def action_reset_to_draft(self):
        for line in self:
            if line.state == 'closed':
                raise UserError(_('Closed BOQ lines cannot be reset.'))
            line.state = 'draft'
        return True

    # ==============================
    # ONCHANGE — Product is source of truth (Odoo-native pattern)
    # ==============================
    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Auto-fill name, UoM, prices, account from the selected product."""
        if self.product_id and not self.section:
            if not self.name:
                self.name = self.product_id.name
            if not self.uom_id:
                self.uom_id = self.product_id.uom_id
            if not self.unit_sale_price:
                self.unit_sale_price = self.product_id.list_price
            if not self.unit_estimated_cost:
                self.unit_estimated_cost = self.product_id.standard_price
            if not self.account_id and self.product_id.property_account_expense_id:
                self.account_id = self.product_id.property_account_expense_id

    @api.onchange('cost_code_id')
    def _onchange_cost_code_id(self):
        """Auto-fill account from cost code if not already set from product."""
        if self.cost_code_id and self.cost_code_id.default_account_id:
            if not self.account_id:
                self.account_id = self.cost_code_id.default_account_id

    # ==============================
    # CONSTRAINTS
    # ==============================
    @api.constrains('quantity_contract', 'quantity_revised',
                    'unit_sale_price', 'unit_estimated_cost')
    def _check_non_negative(self):
        for line in self:
            if line.quantity_contract < 0:
                raise ValidationError(_('Contract quantity cannot be negative.'))
            if line.quantity_revised < 0:
                raise ValidationError(_('Revised quantity cannot be negative.'))
            if line.unit_sale_price < 0:
                raise ValidationError(_('Unit sale price cannot be negative.'))
            if line.unit_estimated_cost < 0:
                raise ValidationError(_('Unit estimated cost cannot be negative.'))

    @api.constrains('parent_id')
    def _check_parent_not_self(self):
        for line in self:
            if line.parent_id and line.parent_id == line:
                raise ValidationError(_('A BOQ line cannot be its own parent.'))

    @api.constrains('section', 'unit_sale_price', 'unit_estimated_cost', 'quantity_contract')
    def _check_section_no_prices(self):
        for line in self:
            if line.section and (
                line.unit_sale_price or line.unit_estimated_cost
                or line.quantity_contract
            ):
                raise ValidationError(
                    _('Section lines should not have prices or quantities.')
                )

    @api.constrains('progress_percent')
    def _check_progress_range(self):
        for line in self:
            if line.progress_percent and (line.progress_percent < 0 or line.progress_percent > 100):
                raise ValidationError(_('Progress percentage must be between 0 and 100.'))

    # ==============================
    # DISPLAY
    # ==============================
    @api.depends('name', 'item_code')
    def _compute_display_name(self):
        for rec in self:
            name = rec.name
            if rec.item_code:
                name = f'[{rec.item_code}] {name}'
            rec.display_name = name

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if not args:
            args = []
        if name:
            domain = ['|',
                ('item_code', operator, name),
                ('name', operator, name),
            ]
            recs = self.search(domain + args, limit=limit)
        else:
            recs = self.search(args, limit=limit)
        return [(rec.id, rec.display_name) for rec in recs]

    def _get_budget_status(self):
        """
        Returns color-based status for tree view display.
        - green: within budget
        - orange: warning (actual+committed approaching estimated)
        - red: over budget
        """
        self.ensure_one()
        if not self.total_estimated_cost:
            return 'default'
        used = self.actual_total_cost + self.committed_total_cost
        ratio = used / self.total_estimated_cost if self.total_estimated_cost else 0
        if ratio > 1.0:
            return 'danger'
        elif ratio > 0.85:
            return 'warning'
        else:
            return 'success'
