# -*- coding: utf-8 -*-

from odoo import api, models, _
from odoo.exceptions import AccessError


class ConstructFlowWorkflowGuardMixin(models.AbstractModel):
    _name = 'constructflow.workflow.guard.mixin'
    _description = 'ConstructFlow Workflow State Guard'

    _constructflow_protected_states = {}
    _constructflow_unlink_states = ('draft',)

    def _check_constructflow_state_access(self, target_state):
        group_xmlid = self._constructflow_protected_states.get(target_state)
        if (
            group_xmlid
            and not self.env.user.has_group(group_xmlid)
            and not self.env.user.has_group('base.group_system')
        ):
            raise AccessError(_(
                'You are not allowed to move this document to the %(state)s state.',
                state=target_state,
            ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_constructflow_state_access(vals.get('state'))
        return super().create(vals_list)

    def write(self, vals):
        self._check_constructflow_state_access(vals.get('state'))
        return super().write(vals)

    def unlink(self):
        if 'state' in self._fields:
            blocked = self.filtered(
                lambda rec: rec.state not in rec._constructflow_unlink_states
            )
            if blocked:
                raise AccessError(_(
                    'Only draft construction documents can be deleted. '
                    'Cancel completed workflow documents to preserve the audit trail.'
                ))
        return super().unlink()
