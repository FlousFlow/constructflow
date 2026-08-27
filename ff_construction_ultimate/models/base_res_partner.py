# -*- coding: utf-8 -*-
# Part of ConstructFlow. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class ResPartner(models.Model):
    _inherit = 'res.partner'

    construction_project_ids = fields.One2many(
        'project.project', 'client_id',
        string='Construction Projects',
        domain=[('is_construction_project', '=', True)],
    )
    construction_project_count = fields.Integer(
        string='Project Count',
        compute='_compute_construction_project_count',
    )
    construction_analytic_account_ids = fields.Many2many(
        'account.analytic.account',
        string='Project Analytic Accounts',
        compute='_compute_construction_analytic_account_ids',
    )

    @api.depends('construction_project_ids')
    def _compute_construction_project_count(self):
        for partner in self:
            partner.construction_project_count = len(
                partner.construction_project_ids
            )

    @api.depends('construction_project_ids.analytic_account_id')
    def _compute_construction_analytic_account_ids(self):
        for partner in self:
            partner.construction_analytic_account_ids = (
                partner.construction_project_ids.mapped('analytic_account_id')
            )

    def action_view_all_analytic_accounts(self):
        """Open all project analytic accounts for this partner."""
        self.ensure_one()
        accounts = self.construction_analytic_account_ids
        if not accounts:
            return {'type': 'ir.actions.act_window_close'}
        return {
            'type': 'ir.actions.act_window',
            'name': _('Analytic Accounts — %s') % self.name,
            'res_model': 'account.analytic.account',
            'view_mode': 'list,form',
            'domain': [('id', 'in', accounts.ids)],
        }

    def action_open_analytic_items(self):
        """Open analytic items for all projects of this partner."""
        self.ensure_one()
        accounts = self.construction_analytic_account_ids
        if not accounts:
            return {'type': 'ir.actions.act_window_close'}
        return {
            'type': 'ir.actions.act_window',
            'name': _('Analytic Items — %s') % self.name,
            'res_model': 'account.analytic.line',
            'view_mode': 'list,form,pivot,graph',
            'domain': [('account_id', 'in', accounts.ids)],
            'context': {'search_default_group_account': 1},
        }
