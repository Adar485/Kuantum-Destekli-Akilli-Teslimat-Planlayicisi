"""Operator commands; never creates demo accounts or sample operational records."""

import argparse
from getpass import getpass
from pydantic import TypeAdapter, EmailStr
from sqlalchemy import select, update
from app.config import get_settings
from app.database.bootstrap import migrate
from app.database.session import Database, make_engine
from app.database.models import User, Organization, Membership, SystemSettings, ActionToken
from app.database.base import utcnow
from app.auth.security import password_hash
from app.domain.enums import Role
from app.services.auth import revoke_sessions


def reset_password(settings):
    email = str(TypeAdapter(EmailStr).validate_python(input("Hesap e-posta: ").strip())).lower()
    password = getpass("Yeni şifre (12-128 karakter): ")
    if not 12 <= len(password) <= 128 or password != getpass("Yeni şifre tekrar: "):
        raise SystemExit("Şifreler eşleşmiyor veya uzunluk geçersiz.")
    database = Database(make_engine(settings.database_url.get_secret_value()))
    try:
        with database.transaction() as db:
            user = db.scalar(select(User).where(User.email == email).with_for_update())
            if not user:
                raise SystemExit("Bu e-posta adresiyle kayıtlı hesap bulunamadı.")
            user.password_hash = password_hash(password)
            revoke_sessions(db, user.id)
            db.execute(
                update(ActionToken)
                .where(ActionToken.user_id == user.id, ActionToken.used_at.is_(None))
                .values(used_at=utcnow())
            )
        print("Şifre yenilendi. Eski oturumlar ve doğrulama/sıfırlama bağlantıları geçersizleştirildi.")
        print("Hesabın etkinlik durumu ve yetkileri değiştirilmedi.")
    finally:
        database.engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["migrate", "init-admin", "reset-password"])
    args = parser.parse_args()
    settings = get_settings()
    if args.command == "reset-password":
        reset_password(settings)
        return
    migrate(settings)
    if args.command == "migrate":
        return
    name = input("İşletme adı: ").strip()
    fullname = input("Yönetici adı soyadı: ").strip()
    email = str(TypeAdapter(EmailStr).validate_python(input("Yönetici e-posta: ").strip())).lower()
    username = input("Kullanıcı adı (küçük harf): ").strip()
    import re

    if len(name) < 2 or len(fullname) < 2 or not re.fullmatch(r"[a-z0-9._-]{3,40}", username):
        raise SystemExit("İşletme, ad soyad veya kullanıcı adı geçersiz.")
    password = getpass("Şifre (en az 12 karakter): ")
    if len(password) < 12 or len(password) > 128 or password != getpass("Şifre tekrar: "):
        raise SystemExit("Şifreler eşleşmiyor veya uzunluk geçersiz.")
    database = Database(make_engine(settings.database_url.get_secret_value()))
    try:
        with database.transaction() as db:
            if db.scalar(select(User.id).where((User.username == username) | (User.email == email))):
                raise SystemExit("Bu kullanıcı adı veya e-posta zaten kayıtlı.")
            org = Organization(name=name)
            db.add(org)
            db.flush()
            user = User(
                username=username,
                email=email,
                full_name=fullname,
                password_hash=password_hash(password),
                role=Role.ADMIN,
                is_active=True,
                email_verified=True,
            )
            db.add(user)
            db.flush()
            db.add(
                Membership(
                    org_id=org.id, user_id=user.id, role=Role.ADMIN, status="active"
                )
            )
            db.add(SystemSettings(org_id=org.id))
        print("İşletme ve yönetici oluşturuldu. Depo, filo ve siparişler uygulamadan girilebilir.")
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
