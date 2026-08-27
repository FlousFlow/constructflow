# -*- coding: utf-8 -*-
"""Shared budget check utility for ConstructFlow.

Used by material requests, subcontract certificates, and any future document
that needs to validate spending against BOQ budget lines.

Usage (mixin):

    class YourModel(models.Model):
        _name = 'your.model.name'
        _inherit = ['constructflow.budget.check.mixin']

    # In your action_approve():
    def action_approve(self):
        for rec in self:
            self._check_boq_budget(lines=rec.line_ids, budget_override=rec.budget_override)
            rec.state = 'approved'
"""

from odoo import models, _
from odoo.exceptions import UserError


class ConstructFlowBudgetCheckMixin(models.AbstractModel):
    _name = 'constructflow.budget.check.mixin'
    _description = 'Budget Check Mixin'

    def _check_boq_budget(self, lines, budget_override=False):
        """Check BOQ budget for a set of lines.

        Each line must have:
          - boq_line_id: the BOQ line to check against
          - Some way to get the amount: estimated_total_cost, current_amount, etc.
          - budget_status: a Selection field to write status into

        Args:
            lines: Recordset of lines with boq_line_id and amount.
            budget_override: Boolean — if True and user is manager, blocks become warnings.

        Returns:
            dict with:
              - warnings: list of warning messages
              - blocked: list of blocked messages
              - has_blocked: bool

        Raises:
            UserError if blocked items exist and no valid override.
        """
        warnings = []
        blocked = []

        for line in lines:
            boq_line = line.boq_line_id
            if not boq_line:
                continue

            # Determine amount — different line models use different fields
            amount = getattr(line, 'estimated_total_cost', 0.0) or \
                     getattr(line, 'current_amount', 0.0) or \
                     getattr(line, 'amount', 0.0)

            if not amount:
                continue

            allowed, status, msg = boq_line.check_budget(amount)

            # Write budget status if the line has the field
            if hasattr(line, 'budget_status'):
                line.budget_status = status

            if not allowed:
                blocked.append(
                    f'{boq_line.name}: {msg}'
                )
            elif status in ('warning', 'over_budget', 'manager_approval'):
                warnings.append(
                    f'{boq_line.name}: {msg}'
                )

        has_blocked = bool(blocked)

        # If blocked items exist, check for override
        if has_blocked:
            if budget_override and self.env.user.has_group(
                    'ff_construction_ultimate.group_construction_manager'):
                warnings.append(
                    _('⚠️ Budget exceeded (overridden by manager):\n%(lines)s',
                      lines='\n'.join(blocked))
                )
            else:
                raise UserError(
                    _('🛑 Budget exceeded:\n%(lines)s\n\n'
                      'To allow override: enable "Budget Override" (requires manager access).',
                      lines='\n'.join(blocked))
                )

        return {
            'warnings': warnings,
            'blocked': blocked,
            'has_blocked': has_blocked,
        }
