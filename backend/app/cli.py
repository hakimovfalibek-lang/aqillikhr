"""Boshqaruv buyruqlari: python -m app.cli <buyruq> --help"""
import argparse
import getpass
import hashlib
import os
import re
import sys
import urllib.request

from sqlalchemy import select

from . import audit, models as m
from .config import get_settings
from .db import SessionLocal
from .orgsettings import OrgSettings
from .security import hash_password, new_token
from .services import demo, retention
from .services.reports import jobs


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("‘", "").replace("’", "")).strip("-")[:70] or "tashkilot"


def ask_password() -> str:
    pw = os.environ.get("AQ_PASSWORD") or getpass.getpass("Parol (kamida 10 belgi): ")
    if len(pw) < 10:
        sys.exit("Parol kamida 10 belgidan iborat bo‘lsin.")
    if "AQ_PASSWORD" not in os.environ and pw != getpass.getpass("Parolni takrorlang: "):
        sys.exit("Parollar mos kelmadi.")
    return pw


def make_org(name: str, email: str, full_name: str, password: str, is_demo: bool) -> None:
    with SessionLocal() as db:
        slug = slugify(name)
        if db.scalar(select(m.Organization.id).where(m.Organization.slug == slug)):
            sys.exit(f"Tashkilot allaqachon bor: {slug}")
        user = db.scalars(select(m.User).where(m.User.email == email.lower())).first()
        if user is None:
            user = m.User(email=email.lower(), full_name=full_name, password_hash=hash_password(password))
            db.add(user)
        org = m.Organization(name=name, slug=slug, is_demo=is_demo, settings=OrgSettings().model_dump(mode="json"))
        db.add(org)
        db.flush()
        db.add(m.Membership(org_id=org.id, user_id=user.id, role="owner"))
        db.flush()
        jobs.ensure_schedules(db, org.id)
        if is_demo:
            demo.seed(db, org, user)
        audit.write(db, org_id=org.id, user_id=user.id, actor="CLI", action="org.create", entity_type="organization", entity_id=org.id, summary=f"Tashkilot yaratildi: {name}", channel="system")
        db.commit()
        print(f"Tayyor: {name} (slug: {slug}). Kirish: {email.lower()}")


def cmd_create_org(a) -> None:
    make_org(a.name, a.email, a.full_name, ask_password(), False)


def cmd_seed_demo(a) -> None:
    pw = os.environ.get("AQ_PASSWORD") or new_token(9)
    make_org(a.name, a.email, "Demo foydalanuvchi", pw, True)
    if "AQ_PASSWORD" not in os.environ:
        print(f"Demo parol (bir marta ko‘rsatiladi): {pw}")


def cmd_genkey(_) -> None:
    from cryptography.fernet import Fernet
    print("BIOMETRIC_KEY=" + Fernet.generate_key().decode())


def cmd_faceid_models(_) -> None:
    from .services.faceid.local import LIVENESS_MODELS, LIVENESS_URL
    d = get_settings().models_dir
    d.mkdir(parents=True, exist_ok=True)
    for name, digest in LIVENESS_MODELS.values():
        with urllib.request.urlopen(LIVENESS_URL + name, timeout=60) as r:  # noqa: S310 (doimiy https manzil)
            data = r.read()
        if hashlib.sha256(data).hexdigest() != digest:
            sys.exit(f"{name}: SHA-256 mos emas, fayl saqlanmadi.")
        (d / name).write_bytes(data)
        print(f"{name}: saqlandi va tekshirildi")


def cmd_retention(_) -> None:
    """Server o'zi har kuni bajaradi (AUTO_RETENTION). Bu buyruq qo'lda ishga tushirish uchun."""
    files, tpl = retention.run()
    print(f"O‘chirildi: {files} dalil fayli, {tpl} biometrik shablon")


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(required=True)
    c = sub.add_parser("create-org", help="Real tashkilot va egasini yaratish")
    c.add_argument("--name", required=True)
    c.add_argument("--email", required=True)
    c.add_argument("--full-name", required=True)
    c.set_defaults(fn=cmd_create_org)
    c = sub.add_parser("seed-demo", help="Alohida DEMO tashkilot yaratish")
    c.add_argument("--name", default="Demo Ombor")
    c.add_argument("--email", default="demo@aqillik.uz")
    c.set_defaults(fn=cmd_seed_demo)
    sub.add_parser("genkey", help="BIOMETRIC_KEY yaratish").set_defaults(fn=cmd_genkey)
    sub.add_parser("faceid-models", help="Tiriklik modellarini yuklab olish").set_defaults(fn=cmd_faceid_models)
    sub.add_parser("retention", help="Muddati o‘tgan fayl va biometrikani o‘chirish").set_defaults(fn=cmd_retention)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
