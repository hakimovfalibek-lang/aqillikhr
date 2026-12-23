from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .models import Organization


class OrgSettings(BaseModel):
    """Tashkilot qoidalari. Barchasi sozlamalar sahifasidan o'zgartiriladi."""
    model_config = ConfigDict(extra="ignore")

    recon_window_minutes: int = Field(default=30, ge=5, le=720)
    # Prototipdagi 1.5x — boshlang'ich qiymat, qonuniy universal qoida emas
    overtime_multiplier: Decimal = Field(default=Decimal("1.5"), ge=1, le=5, decimal_places=2)
    overtime_min_minutes: int = Field(default=30, ge=0, le=240)
    break_threshold_minutes: int = Field(default=360, ge=0, le=720)
    default_min_severity: Literal["info", "warning", "critical"] = "warning"
    evidence_retention_days: int = Field(default=90, ge=7, le=1825)
    # Saytdagi bildirishnomalar markaziga nima chiqsin (hodisalar jurnaliga hammasi yoziladi)
    notify_person: bool = False
    notify_vehicle: bool = True
    # Kritik hisobot qoidalari: bir xil sabab va kamera bo'yicha shu daqiqada ko'pi bilan bitta
    alert_zone: bool = True
    alert_critical: bool = True
    alert_camera: bool = True
    alert_safety_count: int = Field(default=3, ge=0, le=50)         # 0 = o'chiq; soat ichida shuncha xavfsizlik hodisasi
    alert_discrepancy_qty: int = Field(default=3, ge=0, le=100000)  # 0 = o'chiq; hujjatdan farq shundan kam bo'lsa ogohlantirilmaydi
    alert_cooldown_minutes: int = Field(default=30, ge=1, le=1440)
    language: Literal["uz", "ru", "en"] = "uz"   # tili tanlanmagan foydalanuvchi va eski bot chatlari uchun
    # Telegram: bitta kamera va hodisa turi bo'yicha shu soniya ichida takror xabar yuborilmaydi (hodisaning o'zi baribir yoziladi)
    alert_pause_seconds: int = Field(default=60, ge=0, le=3600)
    # Kunbay hisob: shuncha daqiqa ishlagan kun to'liq, shunchasi yarim kun (0,5) hisoblanadi
    full_day_minutes: int = Field(default=360, ge=60, le=720)
    half_day_minutes: int = Field(default=180, ge=30, le=660)
    ai_external: bool = False   # yig'ma raqamlarni tashqi AI xizmatiga yuborishga rozilik
    biometric_retention_days: int = Field(default=365, ge=30, le=1825)


def org_settings(org: Organization) -> OrgSettings:
    return OrgSettings.model_validate(org.settings or {})
