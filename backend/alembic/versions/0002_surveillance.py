"""Jonli kuzatuv: kamera zonalari, aniqlash maydonlari, sayt bildirishnomalari"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('camera_zones',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('camera_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('polygon', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('objects', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('direction', sa.String(length=10), nullable=False),
    sa.Column('schedule', sa.String(length=20), nullable=False),
    sa.Column('severity', sa.String(length=20), nullable=False),
    sa.Column('cooldown_seconds', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("direction IN ('enter', 'exit', 'both')", name=op.f('ck_camera_zones_direction')),
    sa.CheckConstraint("schedule IN ('always', 'after_hours')", name=op.f('ck_camera_zones_schedule')),
    sa.CheckConstraint("severity IN ('warning', 'critical')", name=op.f('ck_camera_zones_severity')),
    sa.CheckConstraint('cooldown_seconds BETWEEN 5 AND 3600', name=op.f('ck_camera_zones_cooldown')),
    sa.ForeignKeyConstraint(['camera_id'], ['cameras.id'], name=op.f('fk_camera_zones_camera_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_camera_zones_org_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_camera_zones')),
    sa.UniqueConstraint('camera_id', 'name', name=op.f('uq_camera_zones_camera_id_name'))
    )
    op.create_index(op.f('ix_camera_zones_camera_id'), 'camera_zones', ['camera_id'], unique=False)
    op.create_index(op.f('ix_camera_zones_org_id'), 'camera_zones', ['org_id'], unique=False)
    op.create_table('alerts',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('severity', sa.String(length=20), nullable=False),
    sa.Column('title', sa.String(length=200), nullable=False),
    sa.Column('body', sa.String(length=400), nullable=False),
    sa.Column('link', sa.String(length=200), nullable=False),
    sa.Column('permission', sa.String(length=40), nullable=False),
    sa.Column('event_id', sa.UUID(), nullable=True),
    sa.Column('is_demo', sa.Boolean(), nullable=False),
    sa.Column('dedupe_key', sa.String(length=200), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("severity IN ('info', 'warning', 'critical')", name=op.f('ck_alerts_severity')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_alerts_event_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_alerts_org_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_alerts')),
    sa.UniqueConstraint('org_id', 'dedupe_key', name=op.f('uq_alerts_org_id_dedupe_key'))
    )
    op.create_index(op.f('ix_alerts_event_id'), 'alerts', ['event_id'], unique=False)
    op.create_index('ix_alerts_org_created', 'alerts', ['org_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_alerts_org_id'), 'alerts', ['org_id'], unique=False)
    op.create_table('alert_reads',
    sa.Column('alert_id', sa.BigInteger(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['alert_id'], ['alerts.id'], name=op.f('fk_alert_reads_alert_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_alert_reads_user_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('alert_id', 'user_id', name=op.f('pk_alert_reads'))
    )
    op.add_column('cameras', sa.Column('source', sa.String(length=10), server_default='real', nullable=False))
    op.add_column('cameras', sa.Column('demo_media', sa.String(length=40), nullable=True))
    op.add_column('cameras', sa.Column('detect_person', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('cameras', sa.Column('detect_vehicle', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('cameras', sa.Column('min_confidence', sa.Numeric(precision=3, scale=2), server_default=sa.text('0.50'), nullable=False))
    op.add_column('cameras', sa.Column('vision', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False))
    op.add_column('cameras', sa.Column('last_inference_at', sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(op.f('ck_cameras_source'), 'cameras', "source IN ('real', 'demo')")
    op.add_column('events', sa.Column('object_type', sa.String(length=20), nullable=True))
    op.add_column('events', sa.Column('track_id', sa.Integer(), nullable=True))
    op.add_column('events', sa.Column('zone_id', sa.UUID(), nullable=True))
    op.add_column('events', sa.Column('detections', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column('events', sa.Column('media_key', sa.String(length=40), nullable=True))
    op.add_column('events', sa.Column('media_at', sa.Numeric(precision=8, scale=2), nullable=True))
    op.add_column('events', sa.Column('is_simulated', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.create_foreign_key(op.f('fk_events_zone_id'), 'events', 'camera_zones', ['zone_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    op.drop_constraint(op.f('fk_events_zone_id'), 'events', type_='foreignkey')
    op.drop_column('events', 'is_simulated')
    op.drop_column('events', 'media_at')
    op.drop_column('events', 'media_key')
    op.drop_column('events', 'detections')
    op.drop_column('events', 'zone_id')
    op.drop_column('events', 'track_id')
    op.drop_column('events', 'object_type')
    op.drop_column('cameras', 'last_inference_at')
    op.drop_column('cameras', 'vision')
    op.drop_column('cameras', 'min_confidence')
    op.drop_column('cameras', 'detect_vehicle')
    op.drop_column('cameras', 'detect_person')
    op.drop_column('cameras', 'demo_media')
    op.drop_constraint(op.f('ck_cameras_source'), 'cameras', type_='check')
    op.drop_column('cameras', 'source')
    op.drop_table('alert_reads')
    op.drop_index(op.f('ix_alerts_org_id'), table_name='alerts')
    op.drop_index('ix_alerts_org_created', table_name='alerts')
    op.drop_index(op.f('ix_alerts_event_id'), table_name='alerts')
    op.drop_table('alerts')
    op.drop_index(op.f('ix_camera_zones_org_id'), table_name='camera_zones')
    op.drop_index(op.f('ix_camera_zones_camera_id'), table_name='camera_zones')
    op.drop_table('camera_zones')
