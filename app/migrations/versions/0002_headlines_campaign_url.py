"""headline options and the campaign's original marketplace URL

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('campaign', sa.Column('url', sa.String(), nullable=True))
    op.create_table('headline_set',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('clip_id', sa.String(), nullable=False),
        sa.Column('version_id', sa.String(), nullable=False),
        sa.Column('direction', sa.String(), nullable=True),
        sa.Column('model', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('payoff', sa.Text(), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('rejected_json', sa.Text(), nullable=True),
        sa.Column('job_id', sa.String(), nullable=True),
        sa.Column('revision_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['clip_id'], ['clip.id']),
        sa.ForeignKeyConstraint(['version_id'], ['clip_version.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_headline_set_clip_id', 'headline_set', ['clip_id'])
    op.create_table('headline_option',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('set_id', sa.String(), nullable=False),
        sa.Column('clip_id', sa.String(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('text', sa.String(), nullable=False),
        sa.Column('approach', sa.String(), nullable=True),
        sa.Column('evidence_json', sa.Text(), nullable=True),
        sa.Column('why', sa.Text(), nullable=True),
        sa.Column('readability', sa.String(), nullable=True),
        sa.Column('warnings_json', sa.Text(), nullable=True),
        sa.Column('recommended', sa.Boolean(), nullable=True),
        sa.Column('selected_at', sa.DateTime(), nullable=True),
        sa.Column('selected_revision_id', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['clip_id'], ['clip.id']),
        sa.ForeignKeyConstraint(['set_id'], ['headline_set.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_headline_option_set_id', 'headline_option', ['set_id'])
    op.create_index('ix_headline_option_clip_id', 'headline_option', ['clip_id'])


def downgrade() -> None:
    op.drop_table('headline_option')
    op.drop_table('headline_set')
    op.drop_column('campaign', 'url')
