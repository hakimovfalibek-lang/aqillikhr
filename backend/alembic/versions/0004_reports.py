"""AI biznes hisobotlari: o'zgarmas nusxa, jadval, kanallar bo'yicha yetkazish"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('report_schedules',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('hour', sa.Integer(), nullable=False),
    sa.Column('minute', sa.Integer(), nullable=False),
    sa.Column('weekday', sa.Integer(), nullable=False),
    sa.Column('month_day', sa.Integer(), nullable=False),
    sa.Column('telegram', sa.Boolean(), nullable=False),
    sa.Column('attach_pdf', sa.Boolean(), nullable=False),
    sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind IN ('daily', 'weekly', 'monthly')", name=op.f('ck_report_schedules_kind')),
    sa.CheckConstraint('hour BETWEEN 0 AND 23 AND minute BETWEEN 0 AND 59', name=op.f('ck_report_schedules_time')),
    sa.CheckConstraint('weekday BETWEEN 1 AND 7 AND month_day BETWEEN 1 AND 28', name=op.f('ck_report_schedules_day')),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_report_schedules_org_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_report_schedules')),
    sa.UniqueConstraint('org_id', 'kind', name=op.f('uq_report_schedules_org_id_kind'))
    )
    op.create_index(op.f('ix_report_schedules_next_run_at'), 'report_schedules', ['next_run_at'], unique=False)
    op.create_index(op.f('ix_report_schedules_org_id'), 'report_schedules', ['org_id'], unique=False)
    op.create_table('reports',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('trigger', sa.String(length=20), nullable=False),
    sa.Column('dedupe_key', sa.String(length=200), nullable=False),
    sa.Column('period_start', sa.DateTime(timezone=True), nullable=False),
    sa.Column('period_end', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('next_attempt_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('lease_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.String(length=500), nullable=True),
    sa.Column('data', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('narrative', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('digest', sa.String(length=64), nullable=True),
    sa.Column('is_demo', sa.Boolean(), nullable=False),
    sa.Column('notify', sa.Boolean(), nullable=False),
    sa.Column('event_id', sa.UUID(), nullable=True),
    sa.Column('rule', sa.String(length=20), nullable=True),
    sa.Column('suppressed', sa.Integer(), nullable=False),
    sa.Column('replaces_id', sa.UUID(), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('generated_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('validated_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind IN ('daily', 'weekly', 'monthly', 'critical', 'financial', 'warehouse', 'workforce')", name=op.f('ck_reports_kind')),
    sa.CheckConstraint("status IN ('queued', 'generating', 'generated', 'validated', 'failed')", name=op.f('ck_reports_status')),
    sa.CheckConstraint("trigger IN ('schedule', 'manual', 'event', 'demo')", name=op.f('ck_reports_trigger')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_reports_created_by'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_reports_event_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_reports_org_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['replaces_id'], ['reports.id'], name=op.f('fk_reports_replaces_id'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reports')),
    sa.UniqueConstraint('org_id', 'dedupe_key', name=op.f('uq_reports_org_id_dedupe_key')),
    sa.UniqueConstraint('org_id', 'number', name=op.f('uq_reports_org_id_number'))
    )
    op.create_index(op.f('ix_reports_event_id'), 'reports', ['event_id'], unique=False)
    op.create_index('ix_reports_org_created', 'reports', ['org_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_reports_org_id'), 'reports', ['org_id'], unique=False)
    op.create_index('ix_reports_queue', 'reports', ['next_attempt_at'], unique=False, postgresql_where=sa.text("status IN ('queued', 'generating')"))
    op.create_table('report_deliveries',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('org_id', sa.UUID(), nullable=False),
    sa.Column('report_id', sa.UUID(), nullable=False),
    sa.Column('channel', sa.String(length=10), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('notification_id', sa.UUID(), nullable=True),
    sa.Column('detail', sa.String(length=300), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("channel IN ('website', 'telegram', 'pdf', 'xlsx')", name=op.f('ck_report_deliveries_channel')),
    sa.CheckConstraint("status IN ('published', 'generated', 'queued', 'simulated', 'not_linked', 'failed')", name=op.f('ck_report_deliveries_status')),
    sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], name=op.f('fk_report_deliveries_notification_id'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], name=op.f('fk_report_deliveries_org_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_report_deliveries_report_id'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_report_deliveries_user_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_report_deliveries'))
    )
    op.create_index(op.f('ix_report_deliveries_org_id'), 'report_deliveries', ['org_id'], unique=False)
    op.create_index('uq_report_deliveries', 'report_deliveries', ['report_id', 'channel', sa.literal_column("coalesce(user_id, '00000000-0000-0000-0000-000000000000'::uuid)")], unique=True)
    op.add_column('memberships', sa.Column('report_units', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('memberships', sa.Column('report_access', sa.Boolean(), nullable=True))
    op.add_column('memberships', sa.Column('report_kinds', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('notifications', sa.Column('report_id', sa.UUID(), nullable=True))
    op.create_index(op.f('ix_notifications_report_id'), 'notifications', ['report_id'], unique=False)
    op.create_foreign_key(op.f('fk_notifications_report_id'), 'notifications', 'reports', ['report_id'], ['id'], ondelete='CASCADE')
    op.add_column('organizations', sa.Column('report_counter', sa.Integer(), server_default='0', nullable=False))
    # Hisobot nusxasi bir marta yoziladi. Telegram, sayt, PDF va Excel shu sababli hech qachon turli raqam ko'rsatmaydi
    op.execute("""
        CREATE FUNCTION reports_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.digest IS NOT NULL AND (NEW.data IS DISTINCT FROM OLD.data OR NEW.narrative IS DISTINCT FROM OLD.narrative OR NEW.digest IS DISTINCT FROM OLD.digest
                OR NEW.period_start <> OLD.period_start OR NEW.period_end <> OLD.period_end OR NEW.kind <> OLD.kind) THEN
                RAISE EXCEPTION 'report snapshot is immutable';
            END IF;
            RETURN NEW;
        END $$""")
    op.execute("CREATE TRIGGER reports_no_change BEFORE UPDATE ON reports FOR EACH ROW EXECUTE FUNCTION reports_immutable()")
    # Mavjud tashkilotlar uchun standart jadval (Toshkent vaqti): har kuni 20:00, dushanba 09:00, oyning 1-kuni 09:00
    op.execute("""
        INSERT INTO report_schedules (id, org_id, kind, enabled, hour, minute, weekday, month_day, telegram, attach_pdf, next_run_at)
        SELECT gen_random_uuid(), o.id, k.kind, true, k.hour, 0, 1, 1, true, true, k.at AT TIME ZONE 'Asia/Tashkent' FROM organizations o CROSS JOIN (
            SELECT 'daily' AS kind, 20 AS hour, date_trunc('day', now() AT TIME ZONE 'Asia/Tashkent') + interval '20 hours' + CASE WHEN extract(hour FROM now() AT TIME ZONE 'Asia/Tashkent') >= 20 THEN interval '1 day' ELSE interval '0' END AS at
            UNION ALL SELECT 'weekly', 9, date_trunc('week', now() AT TIME ZONE 'Asia/Tashkent') + interval '7 days 9 hours'
            UNION ALL SELECT 'monthly', 9, date_trunc('month', now() AT TIME ZONE 'Asia/Tashkent') + interval '1 month 9 hours') k""")



def downgrade() -> None:
    op.execute("DROP TRIGGER reports_no_change ON reports")
    op.execute("DROP FUNCTION reports_immutable()")
    op.drop_column('organizations', 'report_counter')
    op.drop_constraint(op.f('fk_notifications_report_id'), 'notifications', type_='foreignkey')
    op.drop_index(op.f('ix_notifications_report_id'), table_name='notifications')
    op.drop_column('notifications', 'report_id')
    op.drop_column('memberships', 'report_kinds')
    op.drop_column('memberships', 'report_access')
    op.drop_column('memberships', 'report_units')
    op.drop_index('uq_report_deliveries', table_name='report_deliveries')
    op.drop_index(op.f('ix_report_deliveries_org_id'), table_name='report_deliveries')
    op.drop_table('report_deliveries')
    op.drop_index('ix_reports_queue', table_name='reports', postgresql_where=sa.text("status IN ('queued', 'generating')"))
    op.drop_index(op.f('ix_reports_org_id'), table_name='reports')
    op.drop_index('ix_reports_org_created', table_name='reports')
    op.drop_index(op.f('ix_reports_event_id'), table_name='reports')
    op.drop_table('reports')
    op.drop_index(op.f('ix_report_schedules_org_id'), table_name='report_schedules')
    op.drop_index(op.f('ix_report_schedules_next_run_at'), table_name='report_schedules')
    op.drop_table('report_schedules')
