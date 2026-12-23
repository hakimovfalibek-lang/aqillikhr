"""Kunbay ish haqi: kunlik stavka yoki oylik maoshni ish kunlariga bo'lish

Eski soatlik stavkalar yo'qolmaydi (hourly_rate tarix uchun qoladi). Har biridan kunlik stavka chiqariladi: soatlik stavka × xodim smenasidagi sof ish soati
(smena belgilanmagan bo'lsa 8 soat) va "converted" belgisi qo'yiladi: sayt uni tekshirib chiqishni so'raydi. Yakunlangan davrlar o'z formulasi bilan qoladi (method = hourly).

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Stavka tarixi
    op.add_column("employee_rates", sa.Column("pay_mode", sa.String(20), nullable=False, server_default="daily"))
    op.add_column("employee_rates", sa.Column("daily_rate", sa.Numeric(14, 2)))
    op.add_column("employee_rates", sa.Column("monthly_salary", sa.Numeric(14, 2)))
    op.add_column("employee_rates", sa.Column("converted", sa.Boolean, nullable=False, server_default=sa.false()))
    op.alter_column("employee_rates", "hourly_rate", nullable=True, existing_type=sa.Numeric(14, 2))
    op.execute("""
        UPDATE employee_rates r SET converted = true, daily_rate = round(r.hourly_rate * COALESCE((
            SELECT GREATEST(1, (EXTRACT(EPOCH FROM s.end_time - s.start_time) / 3600 + CASE WHEN s.end_time < s.start_time THEN 24 ELSE 0 END) - s.break_minutes / 60.0)
            FROM employees e JOIN shifts s ON s.id = e.shift_id WHERE e.id = r.employee_id), 8), 0)""")
    op.create_check_constraint("pay", "employee_rates", "(pay_mode = 'daily' AND daily_rate IS NOT NULL AND daily_rate >= 0) OR (pay_mode = 'monthly_by_days' AND monthly_salary IS NOT NULL AND monthly_salary >= 0)")
    # Hisob qatorlari
    op.add_column("payroll_periods", sa.Column("method", sa.String(20), nullable=False, server_default="daily"))
    # Eski davrlar soatlik formula bilan hisoblangan. Yakunlangani shunday qoladi, qoralamasi keyingi "Qayta hisoblash"da kunbayga o'tadi
    op.execute("UPDATE payroll_periods SET method = 'hourly'")
    op.create_check_constraint("method", "payroll_periods", "method IN ('daily', 'hourly')")
    op.alter_column("payroll_records", "days_worked", type_=sa.Numeric(6, 1), existing_type=sa.Integer, existing_nullable=False)
    op.add_column("payroll_records", sa.Column("full_days", sa.Integer, nullable=False, server_default="0"))
    op.add_column("payroll_records", sa.Column("half_days", sa.Integer, nullable=False, server_default="0"))
    op.add_column("payroll_records", sa.Column("norm_days", sa.Integer, nullable=False, server_default="0"))
    op.execute("UPDATE payroll_records SET full_days = days_worked")


def downgrade() -> None:
    op.execute("DELETE FROM employee_rates WHERE hourly_rate IS NULL")   # soatlik hisobda bunday stavkaning ma'nosi yo'q
    op.drop_column("payroll_records", "norm_days")
    op.drop_column("payroll_records", "half_days")
    op.drop_column("payroll_records", "full_days")
    op.alter_column("payroll_records", "days_worked", type_=sa.Integer, existing_type=sa.Numeric(6, 1), existing_nullable=False, postgresql_using="ceil(days_worked)::integer")
    op.drop_constraint(op.f("ck_payroll_periods_method"), "payroll_periods")
    op.drop_column("payroll_periods", "method")
    op.drop_constraint(op.f("ck_employee_rates_pay"), "employee_rates")
    op.alter_column("employee_rates", "hourly_rate", nullable=False, existing_type=sa.Numeric(14, 2))
    for c in ("converted", "monthly_salary", "daily_rate", "pay_mode"):
        op.drop_column("employee_rates", c)
