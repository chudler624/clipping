"""owner Story Edit preferences (confirmed scopes), the signals they are proposed from, and clip content categories

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if 'story_preference' not in have:
        op.create_table('story_preference',
            sa.Column('id', sa.String(), nullable=False), sa.Column('scope', sa.String(), nullable=False), sa.Column('scope_key', sa.String(), nullable=False, server_default=''),
            sa.Column('kind', sa.String(), nullable=False), sa.Column('value_json', sa.Text(), nullable=False), sa.Column('status', sa.String(), nullable=False),
            sa.Column('basis', sa.Text(), server_default=''), sa.Column('signal_count', sa.Integer(), server_default='0'), sa.Column('created_at', sa.DateTime()),
            sa.Column('decided_at', sa.DateTime()), sa.PrimaryKeyConstraint('id'))
        op.create_index('ix_story_preference_status', 'story_preference', ['status'])
    if 'story_preference_signal' not in have:
        op.create_table('story_preference_signal',
            sa.Column('id', sa.String(), nullable=False), sa.Column('clip_id', sa.String(), nullable=False), sa.Column('plan_id', sa.String()), sa.Column('kind', sa.String(), nullable=False),
            sa.Column('value_json', sa.Text(), nullable=False), sa.Column('campaign_id', sa.String()), sa.Column('category', sa.String()), sa.Column('preset', sa.String()),
            sa.Column('created_at', sa.DateTime()), sa.ForeignKeyConstraint(['clip_id'], ['clip.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index('ix_story_preference_signal_kind', 'story_preference_signal', ['kind'])
    if 'clip_category' not in have:
        op.create_table('clip_category',
            sa.Column('clip_id', sa.String(), nullable=False), sa.Column('category', sa.String(), nullable=False), sa.Column('updated_at', sa.DateTime()),
            sa.ForeignKeyConstraint(['clip_id'], ['clip.id']), sa.PrimaryKeyConstraint('clip_id'))


def downgrade() -> None:
    op.drop_table('clip_category')
    op.drop_table('story_preference_signal')
    op.drop_table('story_preference')
