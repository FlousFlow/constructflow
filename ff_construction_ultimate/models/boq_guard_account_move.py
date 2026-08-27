# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        help='Global BOQ reference for this invoice/bill.',
        ondelete='set null', index=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        help='Project this invoice/bill belongs to.',
        ondelete='set null', index=True,
    )

    def write(self, vals):
        res = super(AccountMove, self).write(vals)
        if 'payment_state' in vals:
            real_ids = [mid for mid in self.ids if isinstance(mid, int)]
            if real_ids:
                # Batch-load related docs once (avoid N+1 per move)
                client_certs = self.env['construction.certificate'].search(
                    [('invoice_id', 'in', real_ids)]
                )
                sub_certs = self.env['construction.subcontract.certificate'].search(
                    [('vendor_bill_id', 'in', real_ids)]
                )
                retentions = self.env['construction.retention'].search(
                    [('release_invoice_id', 'in', real_ids)]
                )
                cert_by_move = {}
                for cert in client_certs:
                    cert_by_move.setdefault(cert.invoice_id.id, self.env['construction.certificate'])
                    cert_by_move[cert.invoice_id.id] |= cert
                sub_by_move = {}
                for cert in sub_certs:
                    sub_by_move.setdefault(cert.vendor_bill_id.id, self.env['construction.subcontract.certificate'])
                    sub_by_move[cert.vendor_bill_id.id] |= cert
                ret_by_move = {}
                for retention in retentions:
                    ret_by_move.setdefault(retention.release_invoice_id.id, self.env['construction.retention'])
                    ret_by_move[retention.release_invoice_id.id] |= retention

                for move in self:
                    # Update client certificate
                    for cert in cert_by_move.get(move.id, self.env['construction.certificate']):
                        if move.payment_state == 'paid':
                            cert.write({'state': 'paid'})
                        elif move.payment_state in ('not_paid', 'partial', 'in_payment'):
                            cert.write({'state': 'invoiced'})

                    # Update subcontractor certificate
                    for cert in sub_by_move.get(move.id, self.env['construction.subcontract.certificate']):
                        if move.payment_state == 'paid':
                            cert.write({'state': 'paid'})
                        elif move.payment_state in ('not_paid', 'partial', 'in_payment'):
                            cert.write({'state': 'billed'})
                    for retention in ret_by_move.get(move.id, self.env['construction.retention']):
                        if move.payment_state == 'paid':
                            retention.write({'state': 'released'})
                        elif move.payment_state in ('not_paid', 'partial', 'in_payment'):
                            retention.write({'state': 'release_invoiced'})
        return res

    def action_post(self):
        """Protect certificate totals and refresh BOQ costs after posting."""
        for move in self:
            client_cert = self.env['construction.certificate'].search(
                [('invoice_id', '=', move.id)], limit=1,
            )
            if client_cert and not move.currency_id.is_zero(
                move.amount_total - client_cert.net_amount
            ):
                raise UserError(_(
                    'Invoice total must remain equal to certificate net amount '
                    '(%(amount)s).', amount=client_cert.net_amount,
                ))

            subcontract_cert = self.env['construction.subcontract.certificate'].search(
                [('vendor_bill_id', '=', move.id)], limit=1,
            )
            if subcontract_cert and not move.currency_id.is_zero(
                move.amount_total - subcontract_cert.net_amount
            ):
                raise UserError(_(
                    'Vendor bill total must remain equal to certificate net amount '
                    '(%(amount)s).', amount=subcontract_cert.net_amount,
                ))

        res = super().action_post()
        self._invalidate_boq_line_costs()
        return res

    def button_cancel(self):
        """Restore client-certificate and retention states after invoice cancellation."""
        client_certs = self.env['construction.certificate'].search([
            ('invoice_id', 'in', self.ids),
        ])
        retentions = self.env['construction.retention'].search([
            ('release_invoice_id', 'in', self.ids),
        ])
        res = super().button_cancel()
        client_certs.write({'state': 'approved', 'invoice_id': False})
        retentions.write({'state': 'held', 'release_invoice_id': False})
        return res

    def _invalidate_boq_line_costs(self):
        """Invalidate computed cost fields on all BOQ lines referenced by this move."""
        boq_line_ids = set()
        for move in self:
            for line in move.line_ids:
                if line.boq_line_id:
                    boq_line_ids.add(line.boq_line_id.id)
        if boq_line_ids:
            boq_lines = self.env['construction.boq.line'].browse(list(boq_line_ids))
            fields_to_invalidate = [
                'actual_total_cost', 'actual_material_cost',
                'actual_subcontractor_cost', 'actual_labor_cost',
                'actual_equipment_cost', 'actual_site_expense_cost',
                'actual_overhead_cost',
                'committed_purchase_cost', 'committed_subcontractor_cost',
                'committed_total_cost',
            ]
            for fname in fields_to_invalidate:
                self.env.add_to_compute(
                    self.env['construction.boq.line']._fields[fname],
                    boq_lines,
                )


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    boq_line_id = fields.Many2one(
        'construction.boq.line', string='BOQ Line',
        help='Link this accounting line to a BOQ item for cost/revenue tracking.',
        ondelete='set null', index=True,
    )
    cost_code_id = fields.Many2one(
        'construction.cost.code', string='Cost Code',
        domain="[('company_id', '=', company_id)]",
        ondelete='restrict', index=True,
    )
    project_id = fields.Many2one(
        'project.project', string='Project',
        ondelete='set null', index=True,
    )

    @api.onchange('boq_line_id')
    def _onchange_boq_line_id_accounting(self):
        """Auto-fill cost code from BOQ line."""
        if self.boq_line_id:
            if self.boq_line_id.cost_code_id:
                self.cost_code_id = self.boq_line_id.cost_code_id

    def write(self, vals):
        """Override to trigger BOQ line cost recomputation when boq_line_id changes."""
        # Capture old boq_line_ids before write
        old_boq_ids = set()
        if 'boq_line_id' in vals:
            for rec in self:
                if rec.boq_line_id:
                    old_boq_ids.add(rec.boq_line_id.id)
        res = super().write(vals)
        # Invalidate both old and new BOQ lines
        all_boq_ids = old_boq_ids.copy()
        if 'boq_line_id' in vals and vals['boq_line_id']:
            all_boq_ids.add(vals['boq_line_id'])
        if all_boq_ids:
            boq_lines = self.env['construction.boq.line'].browse(list(all_boq_ids))
            fields_to_invalidate = [
                'actual_total_cost', 'actual_material_cost',
                'actual_subcontractor_cost', 'actual_labor_cost',
                'actual_equipment_cost', 'actual_site_expense_cost',
                'actual_overhead_cost',
            ]
            for fname in fields_to_invalidate:
                if fname in boq_lines._fields:
                    self.env.add_to_compute(boq_lines._fields[fname], boq_lines)
        return res
