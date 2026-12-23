import smtplib
from email.message import EmailMessage

from settings import get_setting, is_online


def send_email(to: str, subject: str, text: str):
    address = get_setting("EMAIL_ADDRESS")
    password = get_setting("EMAIL_APP_PASSWORD").replace(" ", "")

    if not address or not password:
        if is_online():
            # Don't show it here, because the codes would end up in the hosting site's logs.
            raise OSError("EMAIL_ADDRESS or EMAIL_APP_PASSWORD is missing")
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
