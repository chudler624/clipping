"""requirements, posting packages, publications, payouts, work log, costs

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('requirement_version',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('campaign_id', sa.String(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('fields_json', sa.Text(), nullable=False),
        sa.Column('brief_text', sa.Text(), nullable=True),
        sa.Column('brief_sha256', sa.String(), nullable=True),
        sa.Column('reason', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']),
        sa.UniqueConstraint('campaign_id', 'number'),
        sa.PrimaryKeyConstraint('id'))
    op.create_table('posting_package',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('clip_id', sa.String(), nullable=False),
        sa.Column('version_id', sa.String(), nullable=False),
        sa.Column('approval_id', sa.String(), nullable=False),
        sa.Column('campaign_id', sa.String(), nullable=False),
        sa.Column('requirement_version_id', sa.String(), nullable=True),
        sa.Column('platform', sa.String(), nullable=False),
        sa.Column('handle', sa.String(), nullable=False),
        sa.Column('file_path', sa.String(), nullable=False),
        sa.Column('file_sha256', sa.String(), nullable=False),
        sa.Column('caption', sa.Text(), nullable=False),
        sa.Column('hashtags_json', sa.Text(), nullable=True),
        sa.Column('credit', sa.String(), nullable=True),
        sa.Column('cta', sa.String(), nullable=True),
        sa.Column('disclosure_json', sa.Text(), nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('needs_revalidation', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']),
        sa.ForeignKeyConstraint(['version_id'], ['clip_version.id']),
        sa.ForeignKeyConstraint(['clip_id'], ['clip.id']),
        sa.ForeignKeyConstraint(['requirement_version_id'], ['requirement_version.id']),
        sa.ForeignKeyConstraint(['approval_id'], ['approval.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_table('package_check',
        sa.Column('id', sa.Integer(), nullable=False, autoincrement=True),
        sa.Column('package_id', sa.String(), nullable=False),
        sa.Column('check_id', sa.String(), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('detail', sa.Text(), nullable=True),
        sa.Column('requirement_version_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['package_id'], ['posting_package.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_table('publication',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('package_id', sa.String(), nullable=False),
        sa.Column('clip_id', sa.String(), nullable=False),
        sa.Column('version_id', sa.String(), nullable=False),
        sa.Column('campaign_id', sa.String(), nullable=False),
        sa.Column('platform', sa.String(), nullable=False),
        sa.Column('handle', sa.String(), nullable=False),
        sa.Column('state', sa.String(), nullable=False),
        sa.Column('post_url', sa.String(), nullable=True),
        sa.Column('posted_at', sa.DateTime(), nullable=True),
        sa.Column('submitted_at', sa.DateTime(), nullable=True),
        sa.Column('deadline_at', sa.DateTime(), nullable=True),
        sa.Column('decided_at', sa.DateTime(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('public_views', sa.Integer(), nullable=True),
        sa.Column('eligible_views', sa.Integer(), nullable=True),
        sa.Column('estimated_cents', sa.Integer(), nullable=True),
        sa.Column('approved_cents', sa.Integer(), nullable=True),
        sa.Column('settled_cents', sa.Integer(), nullable=True),
        sa.Column('settled_at', sa.DateTime(), nullable=True),
        sa.Column('currency', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['version_id'], ['clip_version.id']),
        sa.ForeignKeyConstraint(['package_id'], ['posting_package.id']),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']),
        sa.ForeignKeyConstraint(['clip_id'], ['clip.id']),
        sa.UniqueConstraint('package_id'),
        sa.PrimaryKeyConstraint('id'))
    op.create_table('publication_event',
        sa.Column('id', sa.Integer(), nullable=False, autoincrement=True),
        sa.Column('publication_id', sa.String(), nullable=False),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('at', sa.DateTime(), nullable=True),
        sa.Column('data_json', sa.Text(), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['publication_id'], ['publication.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_table('work_log',
        sa.Column('id', sa.Integer(), nullable=False, autoincrement=True),
        sa.Column('campaign_id', sa.String(), nullable=True),
        sa.Column('clip_id', sa.String(), nullable=True),
        sa.Column('activity', sa.String(), nullable=False),
        sa.Column('minutes', sa.Float(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['clip_id'], ['clip.id']),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_table('cost_entry',
        sa.Column('id', sa.Integer(), nullable=False, autoincrement=True),
        sa.Column('campaign_id', sa.String(), nullable=True),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('cents', sa.Integer(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_requirement_version_campaign_id', 'requirement_version', ['campaign_id'], unique=False)
    op.create_index('ix_posting_package_clip_id', 'posting_package', ['clip_id'], unique=False)
    op.create_index('ix_posting_package_version_id', 'posting_package', ['version_id'], unique=False)
    op.create_index('ux_package_ready', 'posting_package', ['version_id', 'platform', 'handle'], unique=True, sqlite_where=sa.text("status = 'ready'"))
    op.create_index('ix_package_check_package_id', 'package_check', ['package_id'], unique=False)
    op.create_index('ix_publication_clip_id', 'publication', ['clip_id'], unique=False)
    op.create_index('ix_publication_campaign_id', 'publication', ['campaign_id'], unique=False)
    op.create_index('ix_publication_event_publication_id', 'publication_event', ['publication_id'], unique=False)
    op.create_index('ix_work_log_campaign_id', 'work_log', ['campaign_id'], unique=False)
    op.create_index('ix_cost_entry_campaign_id', 'cost_entry', ['campaign_id'], unique=False)


def downgrade() -> None:
    op.drop_table('cost_entry')
    op.drop_table('work_log')
    op.drop_table('publication_event')
    op.drop_table('publication')
    op.drop_table('package_check')
    op.drop_table('posting_package')
    op.drop_table('requirement_version')
