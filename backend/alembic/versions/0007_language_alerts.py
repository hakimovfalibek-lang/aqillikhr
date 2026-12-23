"""Foydalanuvchi tili, Telegram qabul qiluvchining shaxsiy sozlamalari, klip davomiyligi

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("language", sa.String(2)))
    op.create_check_constraint("language", "users", "language IN ('uz', 'ru', 'en')")
    # Telegram: qaysi kamera va hodisa turlari (NULL = hammasi), tinch soatlar, AI hisobotlar
    op.add_column("telegram_recipients", sa.Column("camera_ids", JSONB))
    op.add_column("telegram_recipients", sa.Column("categories", JSONB))
    op.add_column("telegram_recipients", sa.Column("quiet_start", sa.Time))
    op.add_column("telegram_recipients", sa.Column("quiet_end", sa.Time))
    op.add_column("telegram_recipients", sa.Column("quiet_critical", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("telegram_recipients", sa.Column("reports", sa.Boolean, nullable=False, server_default=sa.true()))
    op.create_check_constraint("quiet", "telegram_recipients", "(quiet_start IS NULL) = (quiet_end IS NULL) AND (quiet_start IS NULL OR quiet_start <> quiet_end)")
    op.add_column("report_schedules", sa.Column("attach_xlsx", sa.Boolean, nullable=False, server_default=sa.false()))
    # Tinch soatdan keyin yuboriladigan yoki takror sababli yuborilmagan xabarlar soni keyingi xabarda ko'rsatiladi
    op.add_column("notifications", sa.Column("repeats", sa.Integer, nullable=False, server_default="0"))
    op.add_column("event_evidence", sa.Column("duration", sa.Numeric(8, 1)))


def downgrade() -> None:
    op.drop_column("event_evidence", "duration")
    op.execute("DELETE FROM notifications WHERE kind IN ('clip', 'report_xlsx')")
    op.drop_column("notifications", "repeats")
    op.drop_column("report_schedules", "attach_xlsx")
    op.drop_constraint(op.f("ck_telegram_recipients_quiet"), "telegram_recipients")
    for c in ("reports", "quiet_critical", "quiet_end", "quiet_start", "categories", "camera_ids"):
        op.drop_column("telegram_recipients", c)
    op.drop_constraint(op.f("ck_users_language"), "users")
    op.drop_column("users", "language")
