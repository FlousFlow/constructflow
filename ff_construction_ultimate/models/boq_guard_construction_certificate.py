# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

"""Bridge module: links construction.certificate.line ↔ construction.boq.line.

Since construction.certificate.line lives in 
construction.boq.line lives in  Many2one
link is added HERE (in this module) to avoid circular deps.
"""

from odoo import api, fields, models, _


class ConstructionCertificateLine(models.Model):
    _inherit = 'construction.certificate.line'

    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        ondelete='restrict', index=True,
        help='Link this certificate line to its corresponding BOQ item.',
    )

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id(self):
        """Auto-fill description and unit price from BOQ line."""
        if self.boq_line_id:
            if not self.description:
                self.description = self.boq_line_id.name
            if not self.unit_price:
                self.unit_price = self.boq_line_id.unit_sale_price


class ConstructionBoqLine(models.Model):
    _inherit = 'construction.boq.line'

    certificate_line_ids = fields.One2many(
        'construction.certificate.line', 'boq_line_id',
        string='Certificate Lines',
        help='Client certificate lines linked to this BOQ item.',
    )
    certified_qty = fields.Float(
        string='Certified Quantity',
        digits='Product Unit of Measure',
        compute='_compute_certified_qty', store=True,
        help='Total quantity certified across all client certificates.',
    )
    certified_amount = fields.Monetary(
        string='Certified Amount',
        currency_field='currency_id',
        compute='_compute_certified_qty', store=True,
        help='Total amount certified across all client certificates.',
    )

    @api.depends('certificate_line_ids.current_qty',
                 'certificate_line_ids.current_amount',
                 'certificate_line_ids.certificate_id.state')
    def _compute_certified_qty(self):
        for line in self:
            qty = 0.0
            amt = 0.0
            for cl in line.certificate_line_ids:
                if cl.certificate_id.state in ('approved', 'invoiced', 'paid'):
                    qty += cl.current_qty
                    amt += cl.current_amount
            line.certified_qty = qty
            line.certified_amount = amt
