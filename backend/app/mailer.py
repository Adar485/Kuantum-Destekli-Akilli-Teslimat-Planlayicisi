"""Transactional email outbox. No SMTP traffic occurs unless SMTP_HOST is configured."""

import argparse
from datetime import timedelta
from email.message import EmailMessage
import smtplib
import ssl
from sqlalchemy import select
from app.config import get_settings
from app.database.base import utcnow
from app.database.models import MailOutbox, ActionToken, User
from app.database.session import Database, make_engine
from app.auth.security import token_value


def send_one(database, settings):
    if not settings.smtp_host or not settings.smtp_from:
        return False
    with database.transaction() as db:
        row = db.scalar(
            select(MailOutbox)
            .where(MailOutbox.status == "pending", MailOutbox.next_attempt_at <= utcnow())
            .order_by(MailOutbox.created_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not row:
            return False
        token = db.get(ActionToken, row.token_id)
        user = db.get(User, token.user_id)
        if token.used_at or token.expires_at <= utcnow() or not user.email:
            row.status = "expired"
            return True
        raw = token_value(token, settings)
        path = "/eposta-dogrula" if token.purpose == "verify" else "/sifre-sifirla"
        link = settings.frontend_url.rstrip("/") + path + "?token=" + raw
        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = user.email
        message["Subject"] = {
            "verify": "QUANTUM — E-posta doğrulama",
            "reset": "QUANTUM — Şifre yenileme",
            "invite": "QUANTUM — İşletme daveti",
        }[token.purpose]
        message.set_content(
            "Merhaba,\n\nİşleminizi tamamlamak için bağlantıyı açın:\n"
            + link
            + "\n\nBu bağlantı tek kullanımlıktır. İşlemi siz başlatmadıysanız e-postayı yok sayabilirsiniz.\nQUANTUM Delivery Planner"
        )
        row.attempts += 1
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                if settings.smtp_starttls:
                    smtp.starttls(context=ssl.create_default_context())
                if settings.smtp_user:
                    smtp.login(
                        settings.smtp_user,
                        settings.smtp_password.get_secret_value() if settings.smtp_password else "",
                    )
                smtp.send_message(message)
            row.status = "sent"
            row.sent_at = utcnow()
            row.last_error = None
        except (smtplib.SMTPException, OSError):
            row.last_error = "SMTP_DELIVERY_FAILED"
            row.next_attempt_at = utcnow() + timedelta(seconds=min(3600, 30 * 2**row.attempts))
            if row.attempts >= 5:
                row.status = "failed"
        return True


def main():
    import time

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    if not settings.smtp_host:
        raise SystemExit("SMTP_HOST yapılandırılmalı.")
    database = Database(make_engine(settings.database_url.get_secret_value()))
    try:
        while True:
            sent = send_one(database, settings)
            if args.once:
                break
            if not sent:
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
