import smtplib
from email.message import EmailMessage
from pathlib import Path

# Holds EMAIL_ADDRESS and EMAIL_APP_PASSWORD. Git ignores this file, so they stay private.
SETTINGS = Path(__file__).parent.parent / ".env.local"


def read_settings() -> dict:
    settings = {}
    if SETTINGS.exists():
        for line in SETTINGS.read_text(encoding="utf-8-sig").splitlines():
            name, equals, value = line.partition("=")
            if equals and not name.startswith("#"):
                settings[name.strip()] = value.strip().strip('"')
    return settings


def send_email(to: str, subject: str, text: str):
    settings = read_settings()
    address = settings.get("EMAIL_ADDRESS")
    password = settings.get("EMAIL_APP_PASSWORD", "").replace(" ", "")

    if not address or not password:
        # No email set up yet, so show it in the backend window instead.
        print(f"\n--- Email to {to} ---\n{subject}\n\n{text}\n---\n", flush=True)
        return

    message = EmailMessage()
    message["From"] = f"OnMyWay <{address}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
        server.login(address, password)
        server.send_message(message)
