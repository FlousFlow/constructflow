# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    material_request_id = fields.Many2one(
        'construction.material.request', string='Material Request',
        readonly=True, index=True,
    )


class StockMove(models.Model):
    _inherit = 'stock.move'

    material_request_line_id = fields.Many2one(
        'construction.material.request.line', string='Material Request Line',
        readonly=True, index=True,
    )

    def _action_done(self, cancel_backorder=False):
        res = super()._action_done(cancel_backorder=cancel_backorder)
        # Update material request issued quantities
        for move in self:
            if move.material_request_line_id:
                move.material_request_line_id.invalidate_recordset(['issued_qty'])
                move.material_request_line_id.request_id.action_set_issued()
        return res
