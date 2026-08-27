from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Align legacy material issue status with the linked stock picking truth."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    issues = env['construction.material.issue'].search([
        ('state', '=', 'done'),
        ('picking_id', '!=', False),
        ('picking_id.state', '!=', 'done'),
    ])
    for issue in issues:
        if issue.picking_id.state == 'cancel':
            issue.state = 'cancelled'
        else:
            issue.state = 'confirmed'
        issue.message_post(
            body=(
                'Legacy status corrected during upgrade: the material issue '
                'now follows the actual stock picking state.'
            )
        )
