"""Rol → ruxsat matritsasi. Yagona manba: backend shu yerdan tekshiradi, frontend /auth/me orqali oladi."""

ALL = {
    "dashboard.view", "cameras.view", "cameras.manage", "events.view", "events.review", "evidence.view",
    "employees.view", "employees.manage", "salary.view", "attendance.view", "attendance.manage",
    "biometrics.manage", "faceid.operate", "documents.view", "documents.manage", "payroll.view", "payroll.manage",
    "integrations.view", "integrations.manage", "org.manage", "users.manage", "audit.view",
    "reports.view", "reports.manage",   # AI hisobotlar: ko'rish (tarkibi rolga qarab); jadval, qayta tuzish
    "finance.view", "finance.manage", "finance.propose",   # ko'rish; yozish va tasdiqlash; hodisadan taklif kiritish
}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": set(ALL),
    "director": set(ALL),
    "manager": {
        "dashboard.view", "cameras.view", "cameras.manage", "events.view", "events.review", "evidence.view",
        "employees.view", "attendance.view", "attendance.manage", "faceid.operate", "documents.view",
        "documents.manage", "integrations.view", "finance.propose", "reports.view",
    },
    "hr": {
        "dashboard.view", "employees.view", "employees.manage", "salary.view", "attendance.view",
        "attendance.manage", "biometrics.manage", "faceid.operate", "reports.view",
    },
    "accountant": {
        "dashboard.view", "employees.view", "salary.view", "attendance.view", "documents.view",
        "documents.manage", "payroll.view", "payroll.manage", "finance.view", "finance.manage", "reports.view",
    },
    "viewer": {"dashboard.view", "cameras.view", "events.view", "employees.view", "attendance.view", "documents.view"},
}


def effective(role: str, report_access: bool | None = None) -> set[str]:
    """Rol ruxsati + shaxsiy hisobot ruxsati: kuzatuvchiga ochish yoki boshqa roldan olib qo'yish mumkin. Egadan olib bo'lmaydi."""
    p = set(ROLE_PERMISSIONS[role])
    if report_access is True:
        p.add("reports.view")
    elif report_access is False and role != "owner":
        p -= {"reports.view", "reports.manage"}
    return p


ROLE_LABELS = {
    "owner": "Egasi", "director": "Direktor", "manager": "Menejer", "hr": "HR menejer",
    "accountant": "Hisobchi", "viewer": "Kuzatuvchi",
}
# Kim kimni boshqara oladi: direktor egani o'zgartira olmaydi va ega tayinlay olmaydi.
MANAGEABLE_ROLES = {
    "owner": {"owner", "director", "manager", "hr", "accountant", "viewer"},
    "director": {"manager", "hr", "accountant", "viewer"},
}
