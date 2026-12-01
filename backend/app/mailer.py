"""Email through any SMTP service (Gmail app password, Brevo, Resend SMTP...). Returns None when email is not set up."""
from __future__ import annotations

import smtplib
from collections.abc import Callable
from email.message import EmailMessage

from app.config import Settings

Sender = Callable[[str, str, str], bool]


def make_sender(cfg: Settings) -> Sender | None:
    if not (cfg.smtp_host and cfg.smtp_user and cfg.smtp_password):
        return None

    def send(to: str, subject: str, body: str) -> bool:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = cfg.smtp_from or cfg.smtp_user, to, subject
        msg.set_content(body)
        try:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15) as s:
                s.starttls()
                s.login(cfg.smtp_user, cfg.smtp_password)
                s.send_message(msg)
            return True
        except Exception:
            return False          # a failed email must never break the worker; the in-app message still exists

    return send
