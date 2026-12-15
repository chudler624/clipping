"""promising campaigns: discovered marketplace opportunities and per-marketplace source status

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if 'opportunity' not in have:
        op.create_table('opportunity',
            sa.Column('id', sa.String(), primary_key=True), sa.Column('marketplace', sa.String(), nullable=False), sa.Column('external_id', sa.String(), nullable=False),
            sa.Column('url', sa.String(), nullable=False), sa.Column('name', sa.String(), nullable=False), sa.Column('brand', sa.String()), sa.Column('category', sa.String()),
            sa.Column('fields_json', sa.Text(), server_default='{}'), sa.Column('provenance_json', sa.Text(), server_default='{}'), sa.Column('unknowns_json', sa.Text(), server_default='[]'),
            sa.Column('conflicts_json', sa.Text(), server_default='[]'), sa.Column('score_json', sa.Text(), server_default='{}'),
            sa.Column('verification_status', sa.String(), nullable=False, server_default='listed'), sa.Column('availability', sa.String(), nullable=False, server_default='unresolved'),
            sa.Column('first_discovered_at', sa.DateTime()), sa.Column('last_seen_at', sa.DateTime()), sa.Column('last_checked_at', sa.DateTime()), sa.Column('last_verified_at', sa.DateTime()),
            sa.Column('dismissed_at', sa.DateTime()), sa.Column('dismiss_reason', sa.String()), sa.Column('imported_campaign_id', sa.String()),
            sa.UniqueConstraint('marketplace', 'external_id', name='uq_opportunity_marketplace_external'))
        op.create_index('ix_opportunity_marketplace', 'opportunity', ['marketplace'])
    if 'marketplace_status' not in have:
        op.create_table('marketplace_status',
            sa.Column('marketplace', sa.String(), primary_key=True), sa.Column('name', sa.String(), nullable=False), sa.Column('support', sa.String(), nullable=False),
            sa.Column('status', sa.String(), nullable=False, server_default='unchecked'), sa.Column('method', sa.String()), sa.Column('last_attempt_at', sa.DateTime()),
            sa.Column('last_success_at', sa.DateTime()), sa.Column('listed', sa.Integer()), sa.Column('verified_open', sa.Integer()), sa.Column('error', sa.Text()),
            sa.Column('research_json', sa.Text(), server_default='{}'), sa.Column('run_json', sa.Text(), server_default='{}'))


def downgrade() -> None:
    op.drop_table('marketplace_status')
    op.drop_index('ix_opportunity_marketplace', table_name='opportunity')
    op.drop_table('opportunity')
