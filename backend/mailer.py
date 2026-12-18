"""Send the password-reset email.

Real mail: set SMTP_HOST (and SMTP_PORT=587, SMTP_USER, SMTP_PASSWORD, SMTP_FROM).
No SMTP_HOST (development): the link is written to the server log instead of being emailed.
APP_BASE_URL is the address users open (default http://localhost:8001).
Set MAIL_DEV_OUTBOX=1 in tests to keep the messages in `outbox`.
"""
import logging
import os
import smtplib
from email.message import EmailMessage

log = logging.getLogger("mailer")
outbox = []


def reset_link(token: str) -> str:
    return os.environ.get("APP_BASE_URL", "http://localhost:8001").rstrip("/") + "/app/#reset=" + token


def send_reset(to_email: str, token: str, code: str = None) -> None:
    link = reset_link(token)
    host = os.environ.get("SMTP_HOST")
    if not host:
        log.warning("DEV MODE (no SMTP_HOST): password reset link for %s: %s | code %s", to_email, link, code)
        if os.environ.get("MAIL_DEV_OUTBOX") == "1":
            outbox.append({"to": to_email, "link": link, "token": token, "code": code})
        return
    msg = EmailMessage()
    msg["Subject"] = "Reset your Healthcare Blockchain password"
    msg["From"] = os.environ.get("SMTP_FROM", "no-reply@localhost")
    msg["To"] = to_email
    body = f"Open this link within 30 minutes to choose a new password:\n\n{link}\n\n"
    if code:
        body += f"Or enter this 6-digit code in the app (valid 10 minutes):\n\n{code}\n\nNever share this code with anyone.\n\n"
    msg.set_content(body + "If you did not ask for this, ignore this email.")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=15) as s:
        s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        s.send_message(msg)


def send_notice(to_email: str, subject: str, body: str) -> None:
    """A short notice (for example an appointment update). Same dev mode as send_reset: no SMTP_HOST -> logged only.
    Never contains health details: only the date, time and the new status."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        log.warning("DEV MODE (no SMTP_HOST): notice for %s: %s | %s", to_email, subject, body)
        if os.environ.get("MAIL_DEV_OUTBOX") == "1":
            outbox.append({"to": to_email, "subject": subject, "body": body})
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("SMTP_FROM", "no-reply@localhost")
    msg["To"] = to_email
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=15) as s:
            s.starttls()
            if os.environ.get("SMTP_USER"):
                s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
            s.send_message(msg)
    except Exception:                      # a failed notice must never break the booking
        log.exception("notice email failed")
