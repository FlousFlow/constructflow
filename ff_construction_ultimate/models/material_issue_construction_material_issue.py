# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

import logging
_logger = logging.getLogger(__name__)


class ConstructionMaterialIssue(models.Model):
    """Site Material Issue — dispense stockable products from the site
    warehouse to the project (reduces site stock and records project cost).

    Flow:
    1. Draft: user creates issue with lines (product + qty)
    2. Confirm → creates an internal stock.picking from site location
       to company's scrap/virtual location, with analytic_distribution
       on each stock.move pointing to the project.
    3. When the picking is validated, site stock decreases and the
       project's analytic account records the consumed cost.
    """
    _name = 'construction.material.issue'
    _description = 'Site Material Issue'
    _inherit = [
        'mail.thread', 'mail.activity.mixin',
        'constructflow.workflow.guard.mixin',
    ]
    _constructflow_protected_states = {
        'confirmed': 'ff_construction_ultimate.group_construction_site_engineer',
        'done': 'stock.group_stock_user',
    }
    _check_company_auto = True
    _order = 'date desc, id desc'

    # ── Header ──
    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'),
        tracking=True,
    )
    site_id = fields.Many2one(
        'construction.site', string='Site',
        required=True, ondelete='restrict',
        domain="[('project_id.is_construction_project', '=', True)]",
        tracking=True, index=True, check_company=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        related='site_id.project_id', store=True,
        index=True,
    )
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        related='project_id.analytic_account_id', store=True,
        help='Project analytic account — all consumed costs are recorded here.',
    )
    location_id = fields.Many2one(
        'stock.location', string='Source Location',
        related='site_id.location_id', store=True,
        help='Site warehouse/stock location from which materials are issued.',
    )
    dest_location_id = fields.Many2one(
        'stock.location', string='Destination Location',
        required=True, check_company=True,
        domain="[('company_id', 'in', [company_id, False]), ('usage', '=', 'production')]",
        default=lambda self: self._default_dest_location(),
        help='Where consumed materials go (typically a virtual consumption/scrap location).',
    )
    date = fields.Date(
        string='Issue Date', required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='project_id.company_id', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='company_id.currency_id',
    )

    # ── Lines ──
    line_ids = fields.One2many(
        'construction.material.issue.line', 'issue_id',
        string='Lines',
        copy=True,
    )

    # ── Status & Link ──
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string='State', default='draft', required=True,
        tracking=True, index=True,
    )
    picking_id = fields.Many2one(
        'stock.picking', string='Stock Picking',
        readonly=True, copy=False,
        help='Internal transfer created from this material issue.',
    )
    picking_state = fields.Selection(
        related='picking_id.state', string='Picking State',
    )
    total_amount = fields.Monetary(
        string='Total Cost',
        currency_field='currency_id',
        compute='_compute_total_amount', store=True,
    )

    # ── Computes ──
    @api.depends('line_ids.subtotal')
    def _compute_total_amount(self):
        for rec in self:
            rec.total_amount = sum(rec.line_ids.mapped('subtotal'))

    @api.model
    def _default_dest_location(self):
        """Use Odoo's virtual production location for material consumption."""
        loc = self.env.ref('stock.stock_location_production', raise_if_not_found=False)
        if loc:
            return loc.id
        company = self.env.company
        loc = self.env['stock.location'].search([
            ('usage', '=', 'production'),
            '|', ('company_id', '=', company.id), ('company_id', '=', False)
        ], limit=1)
        return loc.id if loc else False

    @api.onchange('site_id')
    def _onchange_site_id(self):
        """Auto-set the standard consumption location."""
        if self.site_id:
            self.dest_location_id = self._default_dest_location()

    # ── CRUD ──
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.material.issue'
                ) or _('New')
            # Ensure company_id is set (fallback to env.company)
            if not vals.get('company_id'):
                vals['company_id'] = self.env.company.id
        return super().create(vals_list)

    # ── Actions ──
    def action_confirm(self):
        """Create an internal stock.picking to move materials from the site
        warehouse to the destination location.

        Each stock.move carries analytic_distribution so that when the
        picking is validated, the consumed cost is recorded against the
        project's analytic account.
        """
        self.ensure_one()
        if not (
            self.env.is_superuser()
            or self.env.user.has_group(
                'ff_construction_ultimate.group_construction_site_engineer'
            )
        ):
            raise AccessError(_('Only a Site Engineer can confirm a material issue.'))
        if self.state != 'draft':
            raise UserError(_('Only draft issues can be confirmed.'))
        if not self.line_ids:
            raise UserError(_('Please add at least one line.'))
        if not self.location_id:
            raise UserError(_('The site has no stock location configured.'))
        if not self.dest_location_id:
            raise UserError(_('Please select a destination location.'))

        company = self.company_id or self.env.company or self.env['res.company'].search([], limit=1)

        picking_type = self.env['stock.picking.type'].with_context(
            active_test=False
        ).search([
            ('code', '=', 'internal'),
            ('sequence_code', '=', 'INT'),
            ('company_id', '=', company.id),
        ], limit=1)
        if not picking_type:
            raise UserError(_(
                'No internal transfer picking type configured for company %s.',
                company.name,
            ))

        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': self.location_id.id,
            'location_dest_id': self.dest_location_id.id,
            'origin': self.name,
            'scheduled_date': self.date,
            'company_id': company.id,
            'material_issue_id': self.id,
            'project_id': self.project_id.id,
        })

        for line in self.line_ids:
            self.env['stock.move'].create({
                'picking_id': picking.id,
                'product_id': line.product_id.id,
                'description_picking': line.product_id.display_name,
                'product_uom': line.product_id.uom_id.id,
                'product_uom_qty': line.quantity,
                'location_id': self.location_id.id,
                'location_dest_id': self.dest_location_id.id,
                'company_id': company.id,
                'material_issue_line_id': line.id,
                'analytic_account_id': self.analytic_account_id.id,
                'boq_line_id': line.boq_line_id.id,
                'cost_code_id': line.cost_code_id.id,
            })

        # Reservation and actual quantities remain under the warehouse user's
        # control. This preserves availability, lot/serial and backorder flows.
        picking.action_confirm()
        picking.action_assign()
        self.write({
            'picking_id': picking.id,
            'state': 'confirmed',
        })

        self.message_post(body=_(
            'Internal transfer %(picking)s created and reserved from %(src)s '
            'to %(dest)s. A warehouse user must validate the actual quantities.',
            picking=picking.name,
            src=self.location_id.complete_name,
            dest=self.dest_location_id.complete_name,
        ))
        return self.action_view_picking()

    def action_cancel(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError(_('Cannot cancel a completed material issue.'))
            if rec.picking_id and rec.picking_id.state != 'cancel':
                rec.picking_id.action_cancel()
            rec.state = 'cancelled'

    def action_set_done(self):
        """Called via button or automation when the picking is validated."""
        for rec in self:
            rec.state = 'done'
            rec.message_post(body=_(
                '✅ Material issue completed — stock consumed and costs '
                'recorded against project %(project)s.',
                project=rec.project_id.name,
            ))

    def action_reset_to_draft(self):
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(_('Only cancelled issues can be reset to draft.'))
            rec.state = 'draft'

    def action_view_picking(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'res_id': self.picking_id.id,
            'view_mode': 'form',
            'target': 'current',
        }


class ConstructionMaterialIssueLine(models.Model):
    _name = 'construction.material.issue.line'
    _description = 'Material Issue Line'
    _check_company_auto = True
    _order = 'sequence, id'

    issue_id = fields.Many2one(
        'construction.material.issue', string='Issue',
        required=True, ondelete='cascade',
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        compute='_compute_project_id', store=True,
    )
    issue_date = fields.Date(
        related='issue_id.date', string='Issue Date', store=True,
    )
    issue_state = fields.Selection(
        related='issue_id.state', string='Status', store=True,
    )

    @api.depends('issue_id.project_id')
    def _compute_project_id(self):
        for line in self:
            line.project_id = line.issue_id.project_id
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        'product.product', string='Product',
        required=True,
        domain="[('is_storable', '=', True), ('company_id', 'in', [parent.company_id, False])]",
    )
    quantity = fields.Float(
        string='Quantity', required=True, default=1.0,
        digits='Product Unit of Measure',
    )
    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        domain="[('project_id', '=', parent.project_id)]",
        check_company=True,
        help='Link this consumption to a specific BOQ line for cost tracking.',
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        check_company=True,
    )
    unit_cost = fields.Monetary(
        string='Unit Cost',
        currency_field='currency_id',
        compute='_compute_unit_cost', store=True,
    )
    subtotal = fields.Monetary(
        string='Subtotal',
        currency_field='currency_id',
        compute='_compute_subtotal', store=True,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        related='issue_id.currency_id',
    )
    company_id = fields.Many2one(
        'res.company', string='Company',
        related='issue_id.company_id',
    )

    @api.depends('product_id', 'quantity')
    def _compute_unit_cost(self):
        for line in self:
            line.unit_cost = line.product_id.standard_price or 0.0

    @api.depends('quantity', 'unit_cost')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.unit_cost

    @api.constrains('boq_line_id', 'cost_code_id', 'issue_id')
    def _check_line_scope(self):
        for line in self:
            issue = line.issue_id
            if line.boq_line_id and line.boq_line_id.project_id != issue.project_id:
                raise ValidationError(_('The BOQ line must belong to the material issue project.'))
            if line.cost_code_id and line.cost_code_id.company_id != issue.company_id:
                raise ValidationError(_('The cost code must belong to the material issue company.'))

    @api.constrains('quantity')
    def _check_quantity(self):
        for line in self:
            if line.quantity <= 0:
                raise ValidationError(_('Material issue quantity must be greater than zero.'))

    @api.model_create_multi
    def create(self, vals_list):
        issues = self.env['construction.material.issue'].browse(
            [vals.get('issue_id') for vals in vals_list if vals.get('issue_id')]
        )
        if any(issue.state != 'draft' for issue in issues):
            raise UserError(_('Material issue lines can only be added in draft state.'))
        return super().create(vals_list)

    def write(self, vals):
        if any(line.issue_id.state != 'draft' for line in self):
            raise UserError(_('Material issue lines cannot be changed after confirmation.'))
        return super().write(vals)

    def unlink(self):
        if any(line.issue_id.state != 'draft' for line in self):
            raise UserError(_('Material issue lines cannot be deleted after confirmation.'))
        return super().unlink()


# =============================================================================
# Extend stock.picking and stock.move to support material issues
# =============================================================================
class StockPicking(models.Model):
    _inherit = 'stock.picking'

    material_issue_id = fields.Many2one(
        'construction.material.issue', string='Material Issue',
        readonly=True, index=True,
    )

    def _action_done(self):
        res = super()._action_done()
        # Update linked material issues to 'done' when picking is validated
        for picking in self:
            if picking.material_issue_id and picking.material_issue_id.state == 'confirmed':
                picking.material_issue_id.action_set_done()
        return res
        return res


class StockMove(models.Model):
    _inherit = 'stock.move'

    material_issue_line_id = fields.Many2one(
        'construction.material.issue.line', string='Material Issue Line',
        readonly=True, index=True,
    )
