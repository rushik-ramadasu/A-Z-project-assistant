from email.message import EmailMessage
import logging
import smtplib

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_otp_email(to_email: str, otp_code: str, full_name: str = "User") -> bool:
    """Send a 6-digit MFA password-reset OTP email via Resend HTTPS API or SMTP.

    Returns True if delivered via an email provider, False if neither
    RESEND_API_KEY nor SMTP_HOST is configured.
    """
    subject = f"{settings.app_name} — Your Password Reset OTP"
    body = (
        f"Hello {full_name},\n\n"
        f"Your one-time verification code (OTP) to reset your password is:\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in {settings.otp_expire_minutes} minutes.\n"
        f"If you did not request a password reset, you can safely ignore this email.\n"
    )

    if settings.resend_api_key:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.smtp_from_email,
                "to": [to_email],
                "subject": subject,
                "text": body,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        return True

    if not settings.smtp_host:
        logger.warning(
            "No email provider configured (RESEND_API_KEY / SMTP_HOST). Dev OTP for %s: %s",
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
