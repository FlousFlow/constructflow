from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    """Migrate workflow ownership without fabricating accounting configuration."""
    env = api.Environment(cr, SUPERUSER_ID, {})

    # These sequences were historically tied to base.main_company, preventing
    # other companies from generating references.
    for xmlid in (
        'ff_construction_ultimate.seq_material_request',
        'ff_construction_ultimate.seq_site_custody',
        'ff_construction_ultimate.seq_subcontract',
        'ff_construction_ultimate.seq_subcontract_certificate',
        'ff_construction_ultimate.seq_construction_variation_order',
    ):
        sequence = env.ref(xmlid, raise_if_not_found=False)
        if sequence:
            sequence.company_id = False

    Advance = env['construction.advance']
    Certificate = env['construction.certificate']

    # Old "approved" records posted their payment during approval. Preserve
    # their accounting truth by moving only paid records to the new state.
    Advance.search([
        ('state', '=', 'approved'),
        ('payment_id', '!=', False),
    ]).write({'state': 'received'})

    # Old certificates had no explicit advance owner. Link each recovery to
    # the oldest eligible received advance for the same project.
    for certificate in Certificate.search([
        ('advance_recovery', '>', 0),
        ('advance_id', '=', False),
        ('state', 'in', ('approved', 'invoiced', 'paid')),
    ], order='date, id'):
        advance = Advance.search([
            ('project_id', '=', certificate.project_id.id),
            ('state', 'in', ('received', 'partially_recovered')),
        ], order='date, id', limit=1)
        if advance:
            certificate.with_context(
                construction_financial_update=True
            ).advance_id = advance

    advances = Advance.search([
        ('state', 'in', ('received', 'partially_recovered', 'fully_recovered')),
    ])
    if advances:
        env.add_to_compute(Advance._fields['recovered_amount'], advances)
        env.add_to_compute(Advance._fields['remaining_amount'], advances)
