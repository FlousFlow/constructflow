from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Give every existing construction project one canonical stock location."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    # These records moved to ff_account_transfer. Removing them here avoids
    # duplicate accounting entries on upgrades without noisy deletes on fresh installs.
    for xmlid in (
        'ff_construction_ultimate.menu_action_account_payments_transfer',
        'ff_construction_ultimate.action_account_payments_transfer_custom',
        'ff_construction_ultimate.view_account_payment_form_inherit_transfer',
        'ff_construction_ultimate.account_journal_dashboard_kanban_view_inherit',
        'ff_construction_ultimate.action_report_certificate',
    ):
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            record.unlink()

    projects = env['project.project'].search([
        ('is_construction_project', '=', True),
        ('stock_location_id', '=', False),
    ])
    Location = env['stock.location'].with_context(active_test=False)
    for project in projects:
        site_location = project.site_ids.filtered(
            lambda site: site.location_id.usage == 'internal'
            and site.location_id.company_id == project.company_id
        ).mapped('location_id')[:1]
        location = site_location or Location.search([
            ('name', '=', project.name),
            ('usage', '=', 'internal'),
            ('company_id', '=', project.company_id.id),
        ], limit=1)
        if not location:
            location = Location.create({
                'name': project.name,
                'usage': 'internal',
                'company_id': project.company_id.id,
            })
        project.stock_location_id = location
