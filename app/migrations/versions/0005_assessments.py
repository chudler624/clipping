"""editorial assessments (insert-only, per exact version and rubric version)

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    if 'assessment' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table('assessment',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('clip_id', sa.String(), nullable=False),
        sa.Column('version_id', sa.String(), nullable=False),
        sa.Column('file_sha256', sa.String(), nullable=False),
        sa.Column('rubric_version', sa.String(), nullable=False),
        sa.Column('source', sa.String(), nullable=False),
        sa.Column('method', sa.String(), nullable=False),
        sa.Column('awarded', sa.Float(), nullable=False),
        sa.Column('assessed_max', sa.Float(), nullable=False),
        sa.Column('coverage', sa.Float(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('normalized', sa.Float(), nullable=True),
        sa.Column('criteria_json', sa.Text(), nullable=False),
        sa.Column('missing_json', sa.Text(), nullable=True),
        sa.Column('flags_json', sa.Text(), nullable=True),
        sa.Column('supersedes_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['clip_id'], ['clip.id']),
        sa.ForeignKeyConstraint(['version_id'], ['clip_version.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_assessment_clip_id', 'assessment', ['clip_id'])
    op.create_index('ix_assessment_version_id', 'assessment', ['version_id'])


def downgrade() -> None:
    op.drop_table('assessment')
