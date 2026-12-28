"""Plain SMTP delivery for password-reset mail. Failures are logged without addresses or secrets and never reach the caller."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings

logger = logging.getLogger(__name__)


def send_mail(settings: Settings, to: str, subject: str, body: str) -> bool:
    if not settings.email_enabled or settings.smtp_host is None or settings.smtp_from is None:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    try:
        if settings.smtp_security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=15, context=ssl.create_default_context()
            )
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with client:
            if settings.smtp_security == "starttls":
                client.starttls(context=ssl.create_default_context())
            if settings.smtp_user and settings.smtp_password:
                client.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            client.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException):
        logger.warning("Password-reset e-mail could not be sent")
        return False
