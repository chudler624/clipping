"""source leads (channels, videos, direct assets) and campaign intake reports

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if 'source_lead' not in have:
        op.create_table('source_lead',
            sa.Column('id', sa.String(), nullable=False), sa.Column('campaign_id', sa.String(), nullable=False), sa.Column('kind', sa.String(), nullable=False),
            sa.Column('platform', sa.String()), sa.Column('url', sa.String(), nullable=False), sa.Column('label', sa.String()), sa.Column('status', sa.String(), nullable=False, server_default='lead'),
            sa.Column('eligibility', sa.String()), sa.Column('detail_json', sa.Text(), server_default='{}'), sa.Column('found_in', sa.String()), sa.Column('source_id', sa.String()),
            sa.Column('created_at', sa.DateTime()), sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']), sa.ForeignKeyConstraint(['source_id'], ['source.id']),
            sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('campaign_id', 'url', name='uq_source_lead_url'))
        op.create_index('ix_source_lead_campaign_id', 'source_lead', ['campaign_id'])
    if 'campaign_intake' not in have:
        op.create_table('campaign_intake',
            sa.Column('id', sa.String(), nullable=False), sa.Column('campaign_id', sa.String(), nullable=False), sa.Column('report_json', sa.Text(), nullable=False),
            sa.Column('created_at', sa.DateTime()), sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index('ix_campaign_intake_campaign_id', 'campaign_intake', ['campaign_id'])


def downgrade() -> None:
    op.drop_table('campaign_intake')
    op.drop_table('source_lead')
