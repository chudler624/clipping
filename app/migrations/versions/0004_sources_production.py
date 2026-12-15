"""source registration fields and production runs

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Idempotent: a start-up that crashed part-way (or raced another) must not leave the database unable to finish.
    insp = sa.inspect(op.get_bind())
    have = {c['name'] for c in insp.get_columns('source')}
    for name, ty in (('title', sa.String()), ('origin', sa.String()), ('origin_url', sa.String()), ('sha256', sa.String()), ('width', sa.Integer()), ('height', sa.Integer()),
                     ('authorized', sa.Boolean()), ('authorization_note', sa.Text()), ('authorized_at', sa.DateTime())):
        if name not in have:
            op.add_column('source', sa.Column(name, ty, nullable=True))
    if 'production_run' in insp.get_table_names():
        return
    op.create_table('production_run',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('campaign_id', sa.String(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('stage', sa.String(), nullable=True),
        sa.Column('config_json', sa.Text(), nullable=False),
        sa.Column('label', sa.String(), nullable=True),
        sa.Column('prepared_reused', sa.Boolean(), nullable=True),
        sa.Column('prepared_note', sa.Text(), nullable=True),
        sa.Column('result_json', sa.Text(), nullable=True),
        sa.Column('error_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']),
        sa.ForeignKeyConstraint(['source_id'], ['source.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_production_run_campaign_id', 'production_run', ['campaign_id'])
    op.create_index('ix_production_run_source_id', 'production_run', ['source_id'])


def downgrade() -> None:
    op.drop_table('production_run')
