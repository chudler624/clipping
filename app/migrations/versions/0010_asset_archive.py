"""asset archive flag: hidden from default browsing and recommendations, never deleted

Revision ID: 0010
Revises: 0009
"""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('asset')}
    with op.batch_alter_table('asset') as b:
        if 'archived_at' not in cols:
            b.add_column(sa.Column('archived_at', sa.String()))
        if 'archive_reason' not in cols:
            b.add_column(sa.Column('archive_reason', sa.Text()))


def downgrade() -> None:
    with op.batch_alter_table('asset') as b:
        b.drop_column('archive_reason')
        b.drop_column('archived_at')
