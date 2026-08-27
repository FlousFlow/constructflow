# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError


class ConstructionMaterialRequest(models.Model):
    _name = 'construction.material.request'
    _description = 'Material Request'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'approved': 'ff_construction_ultimate.group_construction_project_manager',
    }
    _check_company_auto = True
    _order = 'date_request desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        domain="[('is_construction_project', '=', True)]",
        ondelete='restrict', check_company=True,
    )
    site_id = fields.Many2one(
        'construction.site', string='Site',
        domain="[('project_id', '=', project_id)]",
        check_company=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='project_id.analytic_account_id', store=True,
    )
    requested_by_id = fields.Many2one(
        'res.users', string='Requested By',
        default=lambda self: self.env.user,
    )
    approved_by_id = fields.Many2one(
        'res.users', string='Approved By',
    )
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company,
    )
    date_request = fields.Date(
        string='Request Date', required=True,
        default=fields.Date.context_today,
    )
    date_required = fields.Date(
        string='Date Required',
    )
    source_location_id = fields.Many2one(
        'stock.location', string='Source Location',
        required=True, check_company=True,
        domain="[('company_id', '=', company_id), ('usage', '=', 'internal')]",
        help='Warehouse location to issue materials from.',
    )
    destination_location_id = fields.Many2one(
        'stock.location', string='Destination Location',
        required=True, check_company=True,
        domain="[('company_id', 'in', [company_id, False])]",
        help='Site location to receive materials.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('partially_issued', 'Partially Issued'),
            ('issued', 'Issued'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True, tracking=True,
    )
    line_ids = fields.One2many(
        'construction.material.request.line', 'request_id',
        string='Material Lines',
        copy=True,
    )
    picking_ids = fields.One2many(
        'stock.picking', 'material_request_id',
        string='Stock Transfers',
        readonly=True,
    )
    picking_count = fields.Integer(
        string='Picking Count', compute='_compute_picking_count',
    )
    notes = fields.Text(
        string='Notes',
    )
    budget_override = fields.Boolean(
        string='Budget Override',
        help='Check to bypass budget block (requires Manager or CFO permission).',
    )

    @api.depends('picking_ids')
    def _compute_picking_count(self):
        for rec in self:
            rec.picking_count = len(rec.picking_ids)

    @api.constrains(
        'project_id', 'site_id', 'company_id',
        'source_location_id', 'destination_location_id',
    )
    def _check_project_and_company_scope(self):
        for rec in self:
            if rec.project_id and rec.project_id.company_id != rec.company_id:
                raise ValidationError(_('The material request project must belong to the selected company.'))
            if rec.site_id and rec.site_id.project_id != rec.project_id:
                raise ValidationError(_('The material request site must belong to the selected project.'))
            for location in rec.source_location_id | rec.destination_location_id:
                if location.company_id and location.company_id != rec.company_id:
                    raise ValidationError(_('Material request locations must belong to the request company.'))

    @api.model_create_multi
    def create(self, vals_list):
        target_states = []
        for vals in vals_list:
            target_states.append(vals.pop('state', 'draft'))
            vals['state'] = 'draft'
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.material.request'
                ) or _('New')
        records = super().create(vals_list)
        for record, target_state in zip(records, target_states):
            if target_state != 'draft':
                record.write({'state': target_state})
        return records

    # --- Actions ---
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft requests can be submitted.'))
            if not rec.project_id:
                raise UserError(_('Please select a project before submitting.'))
            if not rec.line_ids:
                raise UserError(_('Add at least one material line.'))
            rec.state = 'submitted'

    def action_approve(self):
        if not (
            self.env.user.has_group(
                'ff_construction_ultimate.group_construction_project_manager'
            )
            or self.env.user.has_group('base.group_system')
        ):
            raise AccessError(_(
                'Only a Construction Project Manager can approve material requests.'
            ))
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('Only submitted requests can be approved.'))
            attachments = self.env['ir.attachment'].search([
                ('res_model', '=', rec._name), ('res_id', '=', rec.id),
            ])
            self.env['construction.required.document.rule'].check_required_documents(
                rec,
                attachments=attachments,
                amount=sum(rec.line_ids.mapped('estimated_total_cost')),
            )
            # Budget check on each line
            budget_warnings = []
            budget_blocked = []
            for line in rec.line_ids:
                if line.boq_line_id:
                    allowed, status, msg = line.boq_line_id.check_budget(
                        line.estimated_total_cost
                    )
                    if not allowed:
                        budget_blocked.append(
                            f'{line.product_id.name}: {msg}'
                        )
                    elif status in ('warning', 'over_budget', 'manager_approval'):
                        budget_warnings.append(
                            f'{line.product_id.name}: {msg}'
                        )
                    line.budget_status = status
            # If blocked lines exist, check for override permission
            if budget_blocked:
                if rec.budget_override and self.env.user.has_group(
                        'ff_construction_ultimate.group_construction_manager'):
                    rec.message_post(
                        body=_(
                            '⚠️ Budget exceeded (overridden by manager):\n%(lines)s',
                            lines='\n'.join(budget_blocked),
                        ))
                else:
                    raise UserError(
                        _('🛑 Budget exceeded:\n%(lines)s\n\n'
                          'To allow override: enable "Budget Override" (requires manager access).',
                          lines='\n'.join(budget_blocked),
                        ))
            rec.approved_by_id = self.env.user.id
            rec.state = 'approved'
            if budget_warnings:
                rec.message_post(
                    body=_('⚠️ Budget warnings:\n') + '\n'.join(budget_warnings)
                )
            # Reset override after successful approval
            rec.budget_override = False

    def action_create_stock_transfer(self):
        """Create a standard stock.picking (internal transfer)."""
        self.ensure_one()
        if self.state not in ('approved', 'partially_issued'):
            raise UserError(_('Request must be approved first.'))

        # Prevent duplicate transfers if there are already active ones in progress
        pending_pickings = self.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        if pending_pickings:
            raise UserError(_(
                'There is already an active stock transfer in progress (%s). '
                'Please validate or cancel it before creating a new one.',
                ', '.join(pending_pickings.mapped('name'))
            ))

        picking_type = self._get_picking_type_id()
        if not picking_type:
            raise UserError(_(
                'No internal transfer operation type is configured for '
                'company %(company)s and source location %(location)s. '
                'Please configure an internal transfer operation for the '
                'source warehouse before issuing materials.',
                company=self.company_id.display_name,
                location=self.source_location_id.display_name,
            ))

        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': self.source_location_id.id,
            'location_dest_id': self.destination_location_id.id,
            'project_id': self.project_id.id,
            'analytic_account_id': self.analytic_account_id.id,
            'material_request_id': self.id,
            'origin': self.name,
            'note': _('Material Request: %s', self.name),
            'company_id': self.company_id.id,
        })

        for line in self.line_ids.filtered(
            lambda l: l.approved_qty > l.issued_qty
        ):
            remaining = line.approved_qty - line.issued_qty
            if remaining > 0:
                self.env['stock.move'].create({
                    'picking_id': picking.id,
                    'product_id': line.product_id.id,
                    'product_uom': line.uom_id.id,
                    'product_uom_qty': remaining,
                    'description_picking': line.description or line.product_id.name,
                    'location_id': self.source_location_id.id,
                    'location_dest_id': self.destination_location_id.id,
                    'boq_line_id': line.boq_line_id.id,
                    'cost_code_id': line.cost_code_id.id,
                    'project_id': self.project_id.id,
                    'analytic_account_id': self.analytic_account_id.id,
                    'material_request_line_id': line.id,
                    'company_id': self.company_id.id,
                })

        picking.action_confirm()
        picking.action_assign()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Stock Transfer'),
            'res_model': 'stock.picking',
            'res_id': picking.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_reject(self):
        for rec in self:
            if rec.state not in ('submitted',):
                raise UserError(_('Only submitted requests can be rejected.'))
            rec.state = 'rejected'

    def action_cancel(self):
        for rec in self:
            if rec.state in ('issued', 'rejected'):
                raise UserError(_('Cannot cancel issued or rejected requests.'))
            rec.state = 'cancelled'
        return True

    def action_set_issued(self):
        for rec in self:
            if rec.state not in ('approved', 'partially_issued'):
                raise UserError(_('Only approved or partially issued requests can be marked as issued.'))
            # A picking may have been validated in the same transaction. Refresh
            # issued quantities before deciding the request state.
            rec.line_ids._compute_issued_qty()
            all_issued = all(
                line.issued_qty >= line.approved_qty
                for line in rec.line_ids
            )
            if all_issued:
                rec.state = 'issued'
            else:
                rec.state = 'partially_issued'

    def _get_picking_type_id(self):
        """Return the source warehouse's internal operation type.

        Internal operation types may legitimately be archived when a warehouse
        uses one-step receipts/deliveries. They are still the correct operation
        type for an explicit site transfer, so the lookup must include archived
        records instead of silently returning an empty recordset.
        """
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', self.company_id.id),
            ('view_location_id', 'parent_of', self.source_location_id.id),
        ], limit=1)
        if warehouse.int_type_id:
            return warehouse.int_type_id

        picking_types = self.env['stock.picking.type'].with_context(
            active_test=False
        )
        picking_type = picking_types.search([
            ('code', '=', 'internal'),
            ('sequence_code', '=', 'INT'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        return picking_type or picking_types.search([
            ('code', '=', 'internal'),
            ('company_id', '=', self.company_id.id),
        ], limit=1, order='sequence asc')

    def action_view_pickings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Stock Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.picking_ids.ids)],
        }


class ConstructionMaterialRequestLine(models.Model):
    _name = 'construction.material.request.line'
    _description = 'Material Request Line'
    _order = 'sequence, id'

    request_id = fields.Many2one(
        'construction.material.request', string='Material Request',
        required=True, ondelete='cascade', index=True,
    )
    sequence = fields.Integer(
        default=10,
    )
    product_id = fields.Many2one(
        'product.product', string='Product',
        required=True,
        domain="[('company_id', 'in', [company_id, False])]",
    )
    description = fields.Char(
        string='Description',
    )
    uom_id = fields.Many2one(
        'uom.uom', string='UoM',
        related='product_id.uom_id',
    )
    requested_qty = fields.Float(
        string='Requested Qty', required=True,
        digits='Product Unit of Measure',
    )
    approved_qty = fields.Float(
        string='Approved Qty',
        digits='Product Unit of Measure',
    )
    issued_qty = fields.Float(
        string='Issued Qty',
        digits='Product Unit of Measure',
        compute='_compute_issued_qty', store=True,
    )
    returned_qty = fields.Float(
        string='Returned Qty',
        digits='Product Unit of Measure',
        compute='_compute_issued_qty', store=True,
    )
    estimated_unit_cost = fields.Monetary(
        string='Est. Unit Cost',
        currency_field='currency_id',
    )
    estimated_total_cost = fields.Monetary(
        string='Est. Total Cost',
        currency_field='currency_id',
        compute='_compute_estimated_total_cost', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='request_id.company_id.currency_id',
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='request_id.project_id', store=True,
    )
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        domain="[('project_id', '=', project_id)]",
        check_company=True,
        ondelete='restrict',
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        check_company=True,
        ondelete='restrict',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='request_id.company_id', store=True,
    )

    @api.constrains('boq_line_id', 'project_id', 'cost_code_id', 'company_id')
    def _check_line_scope(self):
        for line in self:
            if line.boq_line_id and line.boq_line_id.project_id != line.project_id:
                raise ValidationError(_('The BOQ line must belong to the material request project.'))
            if line.cost_code_id and line.cost_code_id.company_id != line.company_id:
                raise ValidationError(_('The cost code must belong to the material request company.'))
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='request_id.analytic_account_id', store=True,
    )
    budget_status = fields.Selection(
        selection=[
            ('ok', 'OK'),
            ('warning', 'Warning'),
            ('over_budget', 'Over Budget'),
            ('manager_approval', 'Manager Approval Required'),
        ],
        string='Budget Status',
    )
    notes = fields.Text(
        string='Notes',
    )

    @api.depends('estimated_unit_cost', 'approved_qty')
    def _compute_estimated_total_cost(self):
        for line in self:
            line.estimated_total_cost = (
                line.estimated_unit_cost * (line.approved_qty or line.requested_qty)
            )

    @api.depends('request_id.picking_ids.move_ids.state',
                 'request_id.picking_ids.move_ids.quantity',
                 'request_id.picking_ids.move_ids.location_id',
                 'request_id.picking_ids.move_ids.location_dest_id')
    def _compute_issued_qty(self):
        self = self.with_context(construction_stock_compute=True)
        for line in self:
            line.issued_qty = 0.0
            line.returned_qty = 0.0

        if not self.ids:
            return

        # Flush related stock moves before reading them via raw SQL
        # so pending in-memory moves are visible to the aggregation.
        self.env['stock.move'].flush_model([
            'material_request_line_id', 'state', 'quantity',
            'location_id', 'location_dest_id',
        ])
        self.env['construction.material.request'].flush_model([
            'source_location_id', 'destination_location_id',
        ])
        self.env.cr.execute("""
            SELECT sm.material_request_line_id,
                   SUM(CASE
                       WHEN sm.state = 'done'
                        AND sm.location_id = mr.source_location_id
                        AND sm.location_dest_id = mr.destination_location_id
                       THEN sm.quantity
                       WHEN sm.state = 'done'
                        AND sm.location_id = mr.destination_location_id
                        AND sm.location_dest_id = mr.source_location_id
                       THEN -sm.quantity
                       ELSE 0 END) AS issued,
                   SUM(CASE
                       WHEN sm.state = 'done'
                        AND sm.location_id = mr.destination_location_id
                        AND sm.location_dest_id = mr.source_location_id
                       THEN sm.quantity ELSE 0 END) AS returned
            FROM stock_move sm
            JOIN construction_material_request_line mrl
              ON mrl.id = sm.material_request_line_id
            JOIN construction_material_request mr
              ON mr.id = mrl.request_id
            WHERE sm.material_request_line_id IN %s
            GROUP BY sm.material_request_line_id
        """, (tuple(self.ids),))
        for row in self.env.cr.dictfetchall():
            line = self.browse(row['material_request_line_id'])
            line.issued_qty = row['issued'] or 0.0
            line.returned_qty = row['returned'] or 0.0

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        if self.boq_line_id:
            if self.boq_line_id.cost_code_id:
                self.cost_code_id = self.boq_line_id.cost_code_id
            if self.boq_line_id.unit_estimated_cost:
                self.estimated_unit_cost = self.boq_line_id.unit_estimated_cost
            if not self.product_id and self.boq_line_id.product_id:
                self.product_id = self.boq_line_id.product_id
            if not self.description:
                self.description = self.boq_line_id.name

    @api.constrains('requested_qty')
    def _check_requested_qty(self):
        for line in self:
            if line.requested_qty <= 0:
                raise ValidationError(_('Requested quantity must be greater than zero.'))

    @api.constrains('approved_qty', 'requested_qty')
    def _check_approved_qty(self):
        for line in self:
            if line.approved_qty < 0:
                raise ValidationError(_('Approved quantity cannot be negative.'))
            if line.approved_qty > line.requested_qty:
                raise ValidationError(
                    _('Approved quantity (%(approved)s) cannot exceed '
                      'requested quantity (%(requested)s).',
                      approved=line.approved_qty, requested=line.requested_qty))

    @api.constrains('estimated_unit_cost')
    def _check_cost(self):
        for line in self:
            if line.estimated_unit_cost < 0:
                raise ValidationError(_('Estimated unit cost cannot be negative.'))

    @api.model_create_multi
    def create(self, vals_list):
        requests = self.env['construction.material.request'].browse(
            [vals.get('request_id') for vals in vals_list if vals.get('request_id')]
        )
        if any(request.state != 'draft' for request in requests):
            raise UserError(_('Material request lines can only be added in draft state.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get('construction_stock_compute'):
            return super().write(vals)
        non_draft = self.filtered(lambda line: line.request_id.state != 'draft')
        if non_draft:
            approval_fields = {'approved_qty', 'estimated_unit_cost', 'budget_status'}
            can_approve = (
                not (set(vals) - approval_fields)
                and all(line.request_id.state == 'submitted' for line in non_draft)
                and (
                    self.env.is_superuser()
                    or self.env.user.has_group('base.group_system')
                    or self.env.user.has_group(
                        'ff_construction_ultimate.group_construction_project_manager'
                    )
                )
            )
            if not can_approve:
                raise UserError(_('Material request lines cannot be changed after approval.'))
        return super().write(vals)

    def unlink(self):
        if any(line.request_id.state != 'draft' for line in self):
            raise UserError(_('Only draft material request lines can be deleted.'))
        return super().unlink()
