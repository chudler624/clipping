"""story edit plans (insert-only)

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if 'story_plan' in set(sa.inspect(op.get_bind()).get_table_names()):
        return
    op.create_table('story_plan',
        sa.Column('id', sa.String(), nullable=False), sa.Column('clip_id', sa.String(), nullable=False), sa.Column('base_version_id', sa.String(), nullable=False),
        sa.Column('catalog_version', sa.String(), nullable=False), sa.Column('planner', sa.String()), sa.Column('model', sa.String()), sa.Column('plan_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime()), sa.ForeignKeyConstraint(['clip_id'], ['clip.id']), sa.ForeignKeyConstraint(['base_version_id'], ['clip_version.id']), sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_story_plan_clip_id', 'story_plan', ['clip_id'])
    op.create_index('ix_story_plan_base_version_id', 'story_plan', ['base_version_id'])


def downgrade() -> None:
    op.drop_table('story_plan')
