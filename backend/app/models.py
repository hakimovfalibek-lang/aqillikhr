"""Ma'lumotlar modeli. Har bir biznes jadvalida org_id bor — tenant chegarasi shu ustun."""
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    ARRAY, BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, LargeBinary,
    Numeric, String, Text, Time, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

TS = DateTime(timezone=True)


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def org_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)


def created() -> Mapped[datetime]:
    return mapped_column(TS, server_default=func.now())


def one_of(column: str, *values: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(repr(v) for v in values)})", name=column)


ROLES = ("owner", "director", "manager", "hr", "accountant", "viewer")
SEVERITIES = ("info", "warning", "critical")
EVENT_STATUSES = ("new", "under_review", "confirmed", "false_positive", "resolved")
INCOME = ("product_sales", "production", "service", "other_income")
EXPENSE = ("payroll", "raw_materials", "utilities", "logistics", "maintenance", "equipment", "warehouse_ops", "inventory_loss", "other_expense")
RECON_STATUSES = ("not_applicable", "matched", "mismatch", "no_document", "manual_review")


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = pk()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    tax_id: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(300))
    phone: Mapped[str | None] = mapped_column(String(40))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    settings: Mapped[dict] = mapped_column(JSONB, default=dict)
    event_counter: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    finance_counter: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    report_counter: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = created()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("language IN ('uz', 'ru', 'en')", name="language"),)
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    language: Mapped[str | None] = mapped_column(String(2))   # uz | ru | en; bo'sh = tashkilot tili
    last_login_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = created()


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id"), one_of("role", *ROLES))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # AI hisobotlar: qaysi bo'linmalar bo'yicha (bo'sh = butun tashkilot), alohida ruxsat (None = rolga ko'ra), Telegramga qaysi turlari (None = hammasi)
    report_units: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    report_access: Mapped[bool | None] = mapped_column(Boolean)
    report_kinds: Mapped[list | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()
    user: Mapped[User] = relationship()
    org: Mapped[Organization] = relationship()


class UserSession(Base):
    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    org_id: Mapped[uuid.UUID] = org_fk()
    csrf_token: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = created()
    last_seen_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(TS)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(300), index=True)
    created_at: Mapped[datetime] = created()


class Warehouse(Base):
    __tablename__ = "warehouses"
    __table_args__ = (UniqueConstraint("org_id", "code"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(150))
    address: Mapped[str | None] = mapped_column(String(300))
    work_start: Mapped[time] = mapped_column(Time, default=time(8, 0))
    work_end: Mapped[time] = mapped_column(Time, default=time(19, 0))
    work_days: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=lambda: [1, 2, 3, 4, 5, 6])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created()


class Camera(Base):
    __tablename__ = "cameras"
    __table_args__ = (
        UniqueConstraint("org_id", "code"), UniqueConstraint("org_id", "name"),
        one_of("zone_type", "storage", "loading", "entrance", "restricted"), one_of("source", "real", "demo"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(50))  # bot.py kamera nomini 50 belgigacha qirqadi
    zone: Mapped[str | None] = mapped_column(String(120))
    zone_type: Mapped[str] = mapped_column(String(20), default="storage")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(TS)
    last_frame_at: Mapped[datetime | None] = mapped_column(TS)
    capture_ok: Mapped[bool | None] = mapped_column(Boolean)
    reported_fps: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    last_error: Mapped[str | None] = mapped_column(String(300))
    last_error_at: Mapped[datetime | None] = mapped_column(TS)
    snapshot_path: Mapped[str | None] = mapped_column(String(200))
    snapshot_at: Mapped[datetime | None] = mapped_column(TS)
    # Aniqlash sozlamalari. Kamera dasturi ularni saytdan oladi
    source: Mapped[str] = mapped_column(String(10), default="real", server_default="real")  # demo — faqat demo tashkilotda
    demo_media: Mapped[str | None] = mapped_column(String(40))
    detect_person: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    detect_vehicle: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    min_confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=Decimal("0.70"), server_default=text("0.70"))
    # Kamera dasturi o'zi haqida yuborgani: model, sinflar, tahlil vaqti, parolsiz manba manzili
    vision: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    last_inference_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = created()
    warehouse: Mapped[Warehouse | None] = relationship()
    zones: Mapped[list["CameraZone"]] = relationship(order_by="CameraZone.created_at", viewonly=True)


class CameraZone(Base):
    """Kamera kadridagi ko'pburchak. Nuqtalar kadrga nisbatan 0..1."""
    __tablename__ = "camera_zones"
    __table_args__ = (UniqueConstraint("camera_id", "name"), one_of("direction", "enter", "exit", "both"), one_of("schedule", "always", "after_hours"),
                      one_of("severity", "warning", "critical"), CheckConstraint("cooldown_seconds BETWEEN 5 AND 3600", name="cooldown"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    camera_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    polygon: Mapped[list] = mapped_column(JSONB)
    objects: Mapped[list] = mapped_column(JSONB)  # person | vehicle
    direction: Mapped[str] = mapped_column(String(10), default="enter")
    schedule: Mapped[str] = mapped_column(String(20), default="always")
    severity: Mapped[str] = mapped_column(String(20), default="critical")
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created()


class ApiKey(Base):
    """Qurilma/bot kalitlari. Faqat SHA-256 xeshi saqlanadi; kalit bir marta ko'rsatiladi."""
    __tablename__ = "api_keys"
    __table_args__ = (one_of("scope", "ingest", "bot"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    name: Mapped[str] = mapped_column(String(100))
    scope: Mapped[str] = mapped_column(String(20))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    last_used_at: Mapped[datetime | None] = mapped_column(TS)
    revoked_at: Mapped[datetime | None] = mapped_column(TS)


class Shift(Base):
    __tablename__ = "shifts"
    __table_args__ = (UniqueConstraint("org_id", "name"), CheckConstraint("break_minutes BETWEEN 0 AND 480", name="break"),
                      CheckConstraint("grace_minutes BETWEEN 0 AND 120", name="grace"),
                      CheckConstraint("start_time <> end_time", name="nonzero"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    name: Mapped[str] = mapped_column(String(80))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    break_minutes: Mapped[int] = mapped_column(Integer, default=60)
    grace_minutes: Mapped[int] = mapped_column(Integer, default=10)
    work_days: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=lambda: [1, 2, 3, 4, 5, 6])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created()


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("org_id", "code"), one_of("status", "active", "on_leave", "terminated"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True)
    shift_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shifts.id", ondelete="RESTRICT"), index=True)
    # Ish haqi xarajati qaysi sex yoki omborga yozilishi. Bo'sh bo'lsa, taqsimlanmagan umumiy xarajat bo'lib ko'rinadi
    finance_unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("finance_units.id", ondelete="SET NULL"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    full_name: Mapped[str] = mapped_column(String(150))
    position: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="active")
    hired_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = created()
    warehouse: Mapped[Warehouse | None] = relationship()
    shift: Mapped[Shift | None] = relationship()


class EmployeeRate(Base):
    """Stavka tarixi: davr o'rtasida stavka o'zgarsa, har kun o'z stavkasi bilan hisoblanadi."""
    __tablename__ = "employee_rates"
    __table_args__ = (UniqueConstraint("employee_id", "effective_from"), CheckConstraint("hourly_rate >= 0", name="rate"),
                      CheckConstraint("(pay_mode = 'daily' AND daily_rate IS NOT NULL AND daily_rate >= 0) OR (pay_mode = 'monthly_by_days' AND monthly_salary IS NOT NULL AND monthly_salary >= 0)", name="pay"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    effective_from: Mapped[date] = mapped_column(Date)
    pay_mode: Mapped[str] = mapped_column(String(20), default="daily", server_default="daily")   # daily | monthly_by_days
    daily_rate: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    monthly_salary: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))   # 2.2 gacha bo'lgan tarix, hisobda qatnashmaydi
    converted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))   # soatlikdan avtomatik chiqarilgan, tasdiqlash so'raladi
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        CheckConstraint("check_out_at IS NULL OR check_out_at > check_in_at", name="order"),
        one_of("verification", "verified", "pending", "rejected"),
        one_of("check_in_method", "manual", "face_id", "demo"),
        Index("uq_attendance_open", "employee_id", "work_date", unique=True,
              postgresql_where=text("check_out_at IS NULL AND verification <> 'rejected'")),
        Index("ix_attendance_org_date", "org_id", "work_date"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"))
    shift_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shifts.id", ondelete="RESTRICT"))
    work_date: Mapped[date] = mapped_column(Date)
    check_in_at: Mapped[datetime] = mapped_column(TS)
    check_out_at: Mapped[datetime | None] = mapped_column(TS)
    check_in_method: Mapped[str] = mapped_column(String(20))
    check_out_method: Mapped[str | None] = mapped_column(String(20))
    verification: Mapped[str] = mapped_column(String(20), default="pending")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(TS)
    late_minutes: Mapped[int] = mapped_column(Integer, default=0)
    regular_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_minutes: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = created()
    employee: Mapped[Employee] = relationship()
    shift: Mapped[Shift | None] = relationship()


class AttendanceCorrection(Base):
    __tablename__ = "attendance_corrections"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    attendance_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attendance_records.id", ondelete="CASCADE"), index=True)
    before: Mapped[dict] = mapped_column(JSONB)
    after: Mapped[dict] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(String(500))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    user: Mapped[User | None] = relationship()


class FaceConsent(Base):
    __tablename__ = "face_consents"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    document_ref: Mapped[str] = mapped_column(String(200))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    granted_at: Mapped[datetime] = created()
    revoked_at: Mapped[datetime | None] = mapped_column(TS)


class FaceTemplate(Base):
    """Rasm saqlanmaydi — faqat shifrlangan 128 o'lchamli vektor."""
    __tablename__ = "face_templates"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), unique=True)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)
    model: Mapped[str] = mapped_column(String(80))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(TS)


class FaceAttempt(Base):
    __tablename__ = "face_attempts"
    __table_args__ = (Index("ix_face_attempts_org_created", "org_id", "created_at"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    employee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"))
    outcome: Mapped[str] = mapped_column(String(30))
    provider: Mapped[str] = mapped_column(String(80))
    liveness_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    match_distance: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    attendance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("attendance_records.id", ondelete="SET NULL"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    employee: Mapped[Employee | None] = relationship()


class InventoryDocument(Base):
    __tablename__ = "inventory_documents"
    __table_args__ = (
        UniqueConstraint("org_id", "doc_type", "number", "doc_date"),
        one_of("doc_type", "incoming", "outgoing"), one_of("status", "draft", "posted", "cancelled"),
        one_of("source", "manual", "csv", "xlsx", "onec", "demo"),
        Index("ix_documents_org_date", "org_id", "doc_date"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warehouses.id", ondelete="RESTRICT"))
    employee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"))
    responsible_name: Mapped[str | None] = mapped_column(String(150))
    counterparty: Mapped[str | None] = mapped_column(String(200))
    doc_type: Mapped[str] = mapped_column(String(20))
    number: Mapped[str] = mapped_column(String(60))
    doc_date: Mapped[datetime] = mapped_column(TS)
    # Eksportda faqat sana bo'lsa False: bunday hujjat vaqt bo'yicha avtomatik solishtirilmaydi
    has_time: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    source: Mapped[str] = mapped_column(String(20), default="manual")
    external_id: Mapped[str | None] = mapped_column(String(100))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    warehouse: Mapped[Warehouse | None] = relationship()
    employee: Mapped[Employee | None] = relationship()
    lines: Mapped[list["DocumentLine"]] = relationship(cascade="all, delete-orphan", order_by="DocumentLine.line_no")


class DocumentLine(Base):
    """O'tkazilgan (posted) hujjat qatorlari — ombor harakati (inventory movement)."""
    __tablename__ = "document_lines"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("inventory_documents.id", ondelete="CASCADE"), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    product_code: Mapped[str | None] = mapped_column(String(80))
    product_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(String(20), default="quti")
    unit_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))   # bir birlikning namunaviy qiymati. 1C importi uni to'ldirmaydi


class DocumentImport(Base):
    __tablename__ = "document_imports"
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    filename: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(20))
    rows_total: Mapped[int] = mapped_column(Integer)
    created_count: Mapped[int] = mapped_column(Integer)
    skipped_count: Mapped[int] = mapped_column(Integer)
    errors: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("org_id", "idempotency_key"), UniqueConstraint("org_id", "number"),
        one_of("severity", *SEVERITIES), one_of("status", *EVENT_STATUSES), one_of("recon_status", *RECON_STATUSES),
        Index("ix_events_org_occurred", "org_id", "occurred_at"), Index("ix_events_org_status", "org_id", "status"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    number: Mapped[int] = mapped_column(Integer)
    camera_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), index=True)
    camera_label: Mapped[str] = mapped_column(String(80))
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warehouses.id", ondelete="SET NULL"))
    zone: Mapped[str | None] = mapped_column(String(120))
    occurred_at: Mapped[datetime] = mapped_column(TS)
    received_at: Mapped[datetime] = created()
    source: Mapped[str] = mapped_column(String(20))  # camera | demo
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20))
    is_incident: Mapped[bool] = mapped_column(Boolean, default=False)
    rule_hits: Mapped[list] = mapped_column(JSONB, default=list)
    # Quyidagilar faqat qurilma haqiqatan yuborgan bo'lsa to'ladi; aks holda NULL
    ai_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    ai_model: Mapped[str | None] = mapped_column(String(80))
    person_count: Mapped[int | None] = mapped_column(Integer)
    direction: Mapped[str | None] = mapped_column(String(20))
    object_count: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    product_code: Mapped[str | None] = mapped_column(String(80))
    employee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"))
    object_type: Mapped[str | None] = mapped_column(String(20))   # person, car, truck ...: model qaytargan sinf
    track_id: Mapped[int | None] = mapped_column(Integer)
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("camera_zones.id", ondelete="SET NULL"))
    detections: Mapped[list] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))  # hodisa lahzasidagi qutilar
    media_key: Mapped[str | None] = mapped_column(String(40))     # demo video va undagi soniya
    media_at: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))  # PPE, yiqilish: hech qanday model tahlil qilmagan
    status: Mapped[str] = mapped_column(String(20), default="new")
    confirmed_kind: Mapped[str | None] = mapped_column(String(30))
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    recon_status: Mapped[str] = mapped_column(String(20), default="not_applicable")
    recon_details: Mapped[dict] = mapped_column(JSONB, default=dict)
    recon_at: Mapped[datetime | None] = mapped_column(TS)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("inventory_documents.id", ondelete="SET NULL"))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    version: Mapped[int] = mapped_column(Integer, default=1)
    camera: Mapped[Camera | None] = relationship()
    warehouse: Mapped[Warehouse | None] = relationship()
    employee: Mapped[Employee | None] = relationship()
    assignee: Mapped[User | None] = relationship()
    document: Mapped[InventoryDocument | None] = relationship()
    evidence: Mapped[list["EventEvidence"]] = relationship(order_by="EventEvidence.created_at", viewonly=True)


class EventEvidence(Base):
    __tablename__ = "event_evidence"
    __table_args__ = (one_of("kind", "image", "video"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(50))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    duration: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))   # soniya, faqat video
    created_at: Mapped[datetime] = created()
    purged_at: Mapped[datetime | None] = mapped_column(TS)


class EventHistory(Base):
    __tablename__ = "event_history"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[uuid.UUID] = org_fk()
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(30))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(20), default="web")  # web | telegram | system
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    user: Mapped[User | None] = relationship()


class PayrollPeriod(Base):
    __tablename__ = "payroll_periods"
    __table_args__ = (UniqueConstraint("org_id", "start_date", "end_date"), one_of("status", "draft", "finalized"), one_of("method", "daily", "hourly"),
                      CheckConstraint("end_date >= start_date", name="range"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    method: Mapped[str] = mapped_column(String(20), default="daily", server_default="daily")   # hourly — 2.2 gacha yakunlangan davrlar
    overtime_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    calculated_at: Mapped[datetime | None] = mapped_column(TS)
    finalized_at: Mapped[datetime | None] = mapped_column(TS)
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    records: Mapped[list["PayrollRecord"]] = relationship(cascade="all, delete-orphan", order_by="PayrollRecord.employee_name")


class PayrollRecord(Base):
    __tablename__ = "payroll_records"
    __table_args__ = (UniqueConstraint("period_id", "employee_id"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    period_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payroll_periods.id", ondelete="CASCADE"))
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="RESTRICT"))
    employee_code: Mapped[str] = mapped_column(String(40))
    employee_name: Mapped[str] = mapped_column(String(150))
    position: Mapped[str | None] = mapped_column(String(100))
    days_worked: Mapped[Decimal] = mapped_column(Numeric(6, 1))   # to'liq kun 1, yarim kun 0,5
    full_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    half_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    norm_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # davrdagi rejali ish kunlari
    regular_minutes: Mapped[int] = mapped_column(Integer)
    overtime_minutes: Mapped[int] = mapped_column(Integer)
    rates: Mapped[list] = mapped_column(JSONB, default=list)
    base_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    overtime_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    bonus_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    deduction_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))


class PayrollAdjustment(Base):
    __tablename__ = "payroll_adjustments"
    __table_args__ = (one_of("kind", "bonus", "deduction"), CheckConstraint("amount > 0", name="amount"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    period_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payroll_periods.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    reason: Mapped[str] = mapped_column(String(300))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()


class TelegramRecipient(Base):
    __tablename__ = "telegram_recipients"
    __table_args__ = (UniqueConstraint("org_id", "chat_id"), one_of("min_severity", *SEVERITIES),
                      one_of("source", "link", "legacy_code"), CheckConstraint("(quiet_start IS NULL) = (quiet_end IS NULL) AND (quiet_start IS NULL OR quiet_start <> quiet_end)", name="quiet"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    chat_id: Mapped[int] = mapped_column(BigInteger)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    display_name: Mapped[str] = mapped_column(String(150))
    source: Mapped[str] = mapped_column(String(20))
    min_severity: Mapped[str] = mapped_column(String(20), default="warning")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)    # /stop va /start orqali o'zi boshqaradi
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)  # faqat admin saytdan
    camera_ids: Mapped[list | None] = mapped_column(JSONB)            # NULL = hamma kamera
    categories: Mapped[list | None] = mapped_column(JSONB)            # NULL = hamma hodisa turi
    quiet_start: Mapped[time | None] = mapped_column(Time)            # tinch soatlar, Toshkent vaqti
    quiet_end: Mapped[time | None] = mapped_column(Time)
    quiet_critical: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))   # kritik xabar tinch soatda ham keladi
    reports: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))          # AI hisobotlar avtomatik kelsin
    created_at: Mapped[datetime] = created()
    user: Mapped[User | None] = relationship()


class TelegramLinkCode(Base):
    __tablename__ = "telegram_link_codes"
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[uuid.UUID] = org_fk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(TS)
    used_at: Mapped[datetime | None] = mapped_column(TS)


class Notification(Base):
    """Telegram uchun outbox. Bot navbatdan oladi (lease) va natijani qaytaradi."""
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("org_id", "dedupe_key"),
        one_of("status", "queued", "leased", "delivered", "failed", "cancelled", "simulated"),
        Index("ix_notifications_queue", "org_id", "status", "next_attempt_at"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    recipient_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("telegram_recipients.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(20))  # event | clip | test | update | report
    report_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    lease_until: Mapped[datetime | None] = mapped_column(TS)
    last_error: Mapped[str | None] = mapped_column(String(300))
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger)
    repeats: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # shu xabardan keyin pauza ichida yuborilmagan takror signallar
    created_at: Mapped[datetime] = created()
    delivered_at: Mapped[datetime | None] = mapped_column(TS)
    recipient: Mapped[TelegramRecipient | None] = relationship()
    event: Mapped[Event | None] = relationship()


class Integration(Base):
    """Tashqi tizimning HAQIQATDA tekshirilgan holati."""
    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("org_id", "kind"), one_of("kind", "telegram_bot", "onec"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    kind: Mapped[str] = mapped_column(String(20))
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    last_seen_at: Mapped[datetime | None] = mapped_column(TS)
    last_success_at: Mapped[datetime | None] = mapped_column(TS)
    last_error: Mapped[str | None] = mapped_column(String(300))
    last_error_at: Mapped[datetime | None] = mapped_column(TS)


class FinanceUnit(Base):
    """Moliyaviy hisobot birligi (cost center): sex yoki ombor."""
    __tablename__ = "finance_units"
    __table_args__ = (UniqueConstraint("warehouse_id"), one_of("kind", "workshop", "warehouse"),
                      Index("uq_finance_units_workshop", "org_id", "name", unique=True, postgresql_where=text("kind = 'workshop'")),
                      CheckConstraint("(kind = 'warehouse') = (warehouse_id IS NOT NULL)", name="warehouse"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    kind: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(150))
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("warehouses.id", ondelete="CASCADE"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = created()


class FinanceEntry(Base):
    """Daromad yoki xarajat yozuvi (faqat demo). Hisobga faqat status='approved' kiradi. Tasdiqlangan yozuv o'chirilmaydi: storno qilinadi."""
    __tablename__ = "finance_entries"
    __table_args__ = (
        UniqueConstraint("org_id", "number"), one_of("kind", "income", "expense"), one_of("status", "draft", "pending", "approved", "rejected", "reversed"),
        one_of("origin", "manual", "seed", "payroll", "incident"), CheckConstraint("amount > 0", name="amount"),
        CheckConstraint(f"(kind = 'income' AND category IN {INCOME!r}) OR (kind = 'expense' AND category IN {EXPENSE!r})", name="category"),
        CheckConstraint("(origin = 'payroll') = (payroll_period_id IS NOT NULL)", name="payroll_link"), CheckConstraint("(origin = 'incident') = (event_id IS NOT NULL)", name="event_link"),
        # Bir davr xarajatga bir marta yoziladi; bir hodisa bo'yicha bir vaqtda bitta amaldagi taklif bo'ladi
        Index("uq_finance_entries_payroll", "payroll_period_id", unique=True, postgresql_where=text("payroll_period_id IS NOT NULL")),
        Index("uq_finance_entries_event", "event_id", unique=True, postgresql_where=text("event_id IS NOT NULL AND status IN ('pending', 'approved')")),
        Index("ix_finance_entries_org_date", "org_id", "entry_date"),
    )
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    number: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(300))
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    currency: Mapped[str] = mapped_column(String(3), default="UZS", server_default="UZS")
    entry_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    origin: Mapped[str] = mapped_column(String(20), default="manual")
    payroll_period_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payroll_periods.id", ondelete="RESTRICT"))
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="RESTRICT"), index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("inventory_documents.id", ondelete="SET NULL"))
    basis: Mapped[dict] = mapped_column(JSONB, default=dict)   # taklif paytidagi asos: hodisa, hujjat, miqdor, qiymat, menejer xulosasi
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(TS)
    decision_note: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(Integer, default=1)
    lines: Mapped[list["FinanceLine"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    creator: Mapped[User | None] = relationship(foreign_keys=[created_by])
    decider: Mapped[User | None] = relationship(foreign_keys=[decided_by])


class FinanceLine(Base):
    """Yozuvning bo'linmalarga to'g'ridan-to'g'ri taqsimoti. Qatorlar yig'indisi yozuv summasiga teng; unit_id bo'sh = taqsimlanmagan."""
    __tablename__ = "finance_lines"
    __table_args__ = (CheckConstraint("amount > 0", name="amount"),)
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    entry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("finance_entries.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("finance_units.id", ondelete="RESTRICT"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    unit: Mapped[FinanceUnit | None] = relationship(lazy="joined")


class LossExposure(Base):
    """Ehtimoliy moliyaviy xavf: hodisa bo'yicha baho. Xarajat EMAS, moliyaviy natijaga ta'sir qilmaydi."""
    __tablename__ = "loss_exposures"
    __table_args__ = (UniqueConstraint("event_id"), one_of("source", "document", "manual"), CheckConstraint("quantity > 0 AND unit_value > 0 AND amount > 0", name="amount"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("inventory_documents.id", ondelete="SET NULL"))
    product: Mapped[str | None] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_value: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    amount: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    source: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    event: Mapped[Event] = relationship()
    document: Mapped[InventoryDocument | None] = relationship()
    creator: Mapped[User | None] = relationship()


REPORT_KINDS = ("daily", "weekly", "monthly", "critical", "financial", "warehouse", "workforce")


class Report(Base):
    """Biznes hisoboti. `data` va `narrative` bir marta yoziladi, keyin o'zgarmaydi (bazada trigger): hamma kanal shu nusxadan chiqadi."""
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("org_id", "number"), UniqueConstraint("org_id", "dedupe_key"), one_of("kind", *REPORT_KINDS), one_of("status", "queued", "generating", "generated", "validated", "failed"),
                      one_of("trigger", "schedule", "manual", "event", "demo"), Index("ix_reports_org_created", "org_id", "created_at"),
                      Index("ix_reports_queue", "next_attempt_at", postgresql_where=text("status IN ('queued', 'generating')")))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    number: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))
    trigger: Mapped[str] = mapped_column(String(20))
    dedupe_key: Mapped[str] = mapped_column(String(200))        # bitta davr yoki hodisa uchun bitta hisobot
    period_start: Mapped[datetime] = mapped_column(TS)
    period_end: Mapped[datetime] = mapped_column(TS)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    lease_until: Mapped[datetime | None] = mapped_column(TS)
    last_error: Mapped[str | None] = mapped_column(String(500))
    data: Mapped[dict | None] = mapped_column(JSONB)            # tekshirilgan raqamlar
    narrative: Mapped[dict | None] = mapped_column(JSONB)       # izohlar, ruxsat guruhlari bo'yicha ajratilgan
    digest: Mapped[str | None] = mapped_column(String(64))      # data + narrative ning SHA-256
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    notify: Mapped[bool] = mapped_column(Boolean, default=True)
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    rule: Mapped[str | None] = mapped_column(String(20))        # kritik qoida: zone, critical, camera, safety, discrepancy
    suppressed: Mapped[int] = mapped_column(Integer, default=0) # takror oralig'ida qo'shilib ketgan shunday signallar
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("reports.id", ondelete="SET NULL"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created()
    generated_at: Mapped[datetime | None] = mapped_column(TS)
    validated_at: Mapped[datetime | None] = mapped_column(TS)
    creator: Mapped[User | None] = relationship()
    event: Mapped[Event | None] = relationship()
    deliveries: Mapped[list["ReportDelivery"]] = relationship(cascade="all, delete-orphan", order_by="ReportDelivery.created_at")


class ReportDelivery(Base):
    """Har kanal alohida kuzatiladi: birining xatosi boshqasiga ta'sir qilmaydi. Telegram qatori holatini bot navbatidan (notifications) oladi."""
    __tablename__ = "report_deliveries"
    __table_args__ = (Index("uq_report_deliveries", "report_id", "channel", text("coalesce(user_id, '00000000-0000-0000-0000-000000000000'::uuid)"), unique=True),
                      one_of("channel", "website", "telegram", "pdf", "xlsx"), one_of("status", "published", "generated", "queued", "simulated", "not_linked", "failed"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(10))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20))
    notification_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("notifications.id", ondelete="SET NULL"))
    detail: Mapped[str | None] = mapped_column(String(300))
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())
    user: Mapped[User | None] = relationship()
    notification: Mapped[Notification | None] = relationship()


class ReportSchedule(Base):
    """Avtomatik hisobot jadvali. next_run_at bazada: server o'chib yonsa ham navbat yo'qolmaydi."""
    __tablename__ = "report_schedules"
    __table_args__ = (UniqueConstraint("org_id", "kind"), one_of("kind", "daily", "weekly", "monthly"), CheckConstraint("hour BETWEEN 0 AND 23 AND minute BETWEEN 0 AND 59", name="time"),
                      CheckConstraint("weekday BETWEEN 1 AND 7 AND month_day BETWEEN 1 AND 28", name="day"))
    id: Mapped[uuid.UUID] = pk()
    org_id: Mapped[uuid.UUID] = org_fk()
    kind: Mapped[str] = mapped_column(String(20))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    hour: Mapped[int] = mapped_column(Integer)
    minute: Mapped[int] = mapped_column(Integer, default=0)
    weekday: Mapped[int] = mapped_column(Integer, default=1)
    month_day: Mapped[int] = mapped_column(Integer, default=1)
    telegram: Mapped[bool] = mapped_column(Boolean, default=True)
    attach_pdf: Mapped[bool] = mapped_column(Boolean, default=True)
    attach_xlsx: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    next_run_at: Mapped[datetime] = mapped_column(TS, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(TS)


class AuditLog(Base):
    """Faqat qo'shiladi: UPDATE/DELETE migratsiyadagi trigger bilan taqiqlangan."""
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_org_created", "org_id", "created_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    actor: Mapped[str] = mapped_column(String(200))
    channel: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(String(400))
    changes: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created()


class Alert(Base):
    """Sayt ichidagi bildirishnoma. Telegram yetkazish holati bilan bog'liq emas (notifications jadvali)."""
    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("org_id", "dedupe_key"), one_of("severity", *SEVERITIES), Index("ix_alerts_org_created", "org_id", "created_at"))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[uuid.UUID] = org_fk()
    kind: Mapped[str] = mapped_column(String(20))   # zone, person, vehicle, ppe, fall, goods, camera, attendance, payroll, other
    severity: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(400))
    link: Mapped[str] = mapped_column(String(200))
    permission: Mapped[str] = mapped_column(String(40))   # shu ruxsati bor foydalanuvchiga ko'rinadi
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class AlertRead(Base):
    __tablename__ = "alert_reads"
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    read_at: Mapped[datetime] = created()
