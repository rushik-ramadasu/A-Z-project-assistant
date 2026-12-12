from email.message import EmailMessage
import logging
import smtplib

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_otp_email(to_email: str, otp_code: str, full_name: str = "User") -> bool:
    """Send a 6-digit MFA password-reset OTP email via SMTP.

    Returns True if delivered via SMTP, False if SMTP is not configured
    (in which case the code is logged for local development).
    """
    subject = f"{settings.app_name} — Your Password Reset OTP"
    body = (
        f"Hello {full_name},\n\n"
        f"Your one-time verification code (OTP) to reset your password is:\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in {settings.otp_expire_minutes} minutes.\n"
        f"If you did not request a password reset, you can safely ignore this email.\n"
    )

    if not settings.smtp_host:
        logger.warning(
            "SMTP_HOST is not configured. Dev OTP for %s: %s",
            to_email,
            otp_code,
        )
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
    return True
