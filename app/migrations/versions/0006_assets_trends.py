"""asset library, per-campaign clearances, trend references and clip audio references

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    have = set(sa.inspect(op.get_bind()).get_table_names())
    if 'asset' not in have:
        op.create_table('asset',
            sa.Column('id', sa.String(), nullable=False), sa.Column('type', sa.String(), nullable=False), sa.Column('title', sa.String(), nullable=False),
            sa.Column('creator', sa.String()), sa.Column('source_url', sa.String()), sa.Column('source_ref', sa.String()), sa.Column('acquired_at', sa.String()),
            sa.Column('file_path', sa.String(), nullable=False), sa.Column('sha256', sa.String(), nullable=False), sa.Column('bytes', sa.Integer()),
            sa.Column('duration_s', sa.Float()), sa.Column('format', sa.String()), sa.Column('origin', sa.String()), sa.Column('creation_method', sa.Text()),
            sa.Column('license_name', sa.String()), sa.Column('license_source', sa.String()), sa.Column('license_evidence', sa.Text()),
            sa.Column('commercial_use', sa.String()), sa.Column('sync_permission', sa.String()), sa.Column('modification_permission', sa.String()),
            sa.Column('attribution_required', sa.String()), sa.Column('attribution_text', sa.Text()), sa.Column('has_lyrics', sa.String()), sa.Column('platform_scope', sa.String()),
            sa.Column('geo_restrictions', sa.String()), sa.Column('campaign_restrictions', sa.Text()), sa.Column('content_id_info', sa.Text()),
            sa.Column('expires_at', sa.String()), sa.Column('last_verified_at', sa.DateTime()), sa.Column('owner_confirmed', sa.Boolean()),
            sa.Column('use_scope', sa.String()), sa.Column('mood', sa.String()), sa.Column('purposes_json', sa.Text()), sa.Column('notes', sa.Text()),
            sa.Column('created_at', sa.DateTime()), sa.PrimaryKeyConstraint('id'), sa.UniqueConstraint('sha256'))
        op.create_index('ix_asset_type', 'asset', ['type'])
    if 'asset_clearance' not in have:
        op.create_table('asset_clearance',
            sa.Column('id', sa.String(), nullable=False), sa.Column('asset_id', sa.String(), nullable=False), sa.Column('campaign_id', sa.String(), nullable=False),
            sa.Column('status', sa.String(), nullable=False), sa.Column('evidence', sa.Text()), sa.Column('created_at', sa.DateTime()),
            sa.ForeignKeyConstraint(['asset_id'], ['asset.id']), sa.ForeignKeyConstraint(['campaign_id'], ['campaign.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index('ix_asset_clearance_asset_id', 'asset_clearance', ['asset_id'])
        op.create_index('ix_asset_clearance_campaign_id', 'asset_clearance', ['campaign_id'])
    if 'trend_reference' not in have:
        op.create_table('trend_reference',
            sa.Column('id', sa.String(), nullable=False), sa.Column('title', sa.String(), nullable=False), sa.Column('artist', sa.String()), sa.Column('url', sa.String()),
            sa.Column('platform', sa.String()), sa.Column('date_spotted', sa.String()), sa.Column('date_checked', sa.String()), sa.Column('mood', sa.String()),
            sa.Column('suggested_use', sa.Text()), sa.Column('evidence_kind', sa.String()), sa.Column('evidence_note', sa.Text()), sa.Column('popularity_evidence', sa.Text()),
            sa.Column('owner_note', sa.Text()), sa.Column('rights_status', sa.String()), sa.Column('campaign_ids_json', sa.Text()), sa.Column('notes', sa.Text()),
            sa.Column('created_at', sa.DateTime()), sa.Column('updated_at', sa.DateTime()), sa.PrimaryKeyConstraint('id'))
    if 'clip_audio_reference' not in have:
        op.create_table('clip_audio_reference',
            sa.Column('id', sa.String(), nullable=False), sa.Column('version_id', sa.String(), nullable=False), sa.Column('trend_id', sa.String(), nullable=False),
            sa.Column('treatment', sa.String(), nullable=False), sa.Column('note', sa.Text()), sa.Column('created_at', sa.DateTime()),
            sa.ForeignKeyConstraint(['version_id'], ['clip_version.id']), sa.ForeignKeyConstraint(['trend_id'], ['trend_reference.id']), sa.PrimaryKeyConstraint('id'))
        op.create_index('ix_clip_audio_reference_version_id', 'clip_audio_reference', ['version_id'])


def downgrade() -> None:
    for t in ('clip_audio_reference', 'trend_reference', 'asset_clearance', 'asset'):
        op.drop_table(t)
