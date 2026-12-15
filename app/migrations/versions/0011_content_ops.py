"""publication detail (final caption, submission and payout references, hands-on minutes, window provenance), additional-publication copies, public campaign observations

Revision ID: 0011
Revises: 0010
"""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

PUB_COLS = [
    ('final_caption', sa.Text()), ('notes', sa.Text()), ('submission_ref', sa.String()), ('submitted_url', sa.String()), ('evidence_notes', sa.Text()),
    ('window_minutes', sa.Float()), ('window_source', sa.String()), ('window_requirement_version_id', sa.String()),
    ('marketplace_ref', sa.String()), ('marketplace_feedback', sa.Text()), ('resubmission', sa.String()),
    ('payment_ref', sa.String()), ('gross_cents', sa.Integer()), ('fee_cents', sa.Integer()), ('hands_on_minutes', sa.Float()),
]


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    have = set(insp.get_table_names())
    pub = {c['name'] for c in insp.get_columns('publication')}
    with op.batch_alter_table('publication') as b:
        for name, typ in PUB_COLS:
            if name not in pub:
                b.add_column(sa.Column(name, typ))
    pkg = {c['name'] for c in insp.get_columns('posting_package')}
    if 'copy_number' not in pkg:
        with op.batch_alter_table('posting_package') as b:
            b.add_column(sa.Column('copy_number', sa.Integer(), nullable=False, server_default='1'))
    op.execute('DROP INDEX IF EXISTS ux_package_ready')
    op.create_index('ux_package_ready', 'posting_package', ['version_id', 'platform', 'handle', 'copy_number'], unique=True, sqlite_where=sa.text("status = 'ready'"))
    if 'campaign_observation' not in have:
        op.create_table('campaign_observation',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True), sa.Column('campaign_id', sa.String(), nullable=False), sa.Column('observed_at', sa.DateTime()),
            sa.Column('ok', sa.Boolean(), nullable=False), sa.Column('error_code', sa.String()), sa.Column('error', sa.Text()), sa.Column('source_url', sa.String()),
            sa.Column('text_sha256', sa.String()), sa.Column('listing_json', sa.Text(), server_default='{}'), sa.Column('diff_json', sa.Text(), server_default='[]'),
            sa.Column('page_text', sa.Text()), sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']))
        op.create_index('ix_campaign_observation_campaign_id', 'campaign_observation', ['campaign_id'])


def downgrade() -> None:
    op.drop_table('campaign_observation')
    op.execute('DROP INDEX IF EXISTS ux_package_ready')
    with op.batch_alter_table('posting_package') as b:
        b.drop_column('copy_number')
    op.create_index('ux_package_ready', 'posting_package', ['version_id', 'platform', 'handle'], unique=True, sqlite_where=sa.text("status = 'ready'"))
    with op.batch_alter_table('publication') as b:
        for name, _t in reversed(PUB_COLS):
            b.drop_column(name)
