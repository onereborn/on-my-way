import hashlib
import hmac
import secrets
import time
from contextlib import closing
from typing import Literal

from fastapi import HTTPException

from database import connect
from emails import send_email

Purpose = Literal["verify", "reset", "change"]

FIFTEEN_MINUTES = 60 * 15
ONE_MINUTE = 60
TRIES = 5

SUBJECTS = {
    "verify": "Check your email for OnMyWay",
    "reset": "Reset your OnMyWay password",
    "change": "Check your new email for OnMyWay",
}


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS codes (
                userId TEXT NOT NULL,
                purpose TEXT NOT NULL,
                codeHash BLOB NOT NULL,
                sentAt INTEGER NOT NULL,
                expires INTEGER NOT NULL,
                triesLeft INTEGER NOT NULL,
                PRIMARY KEY (userId, purpose)
            )
            """
        )


create_table()


def hash_code(code: str, user_id: str, email: str) -> bytes:
    # The email is part of it, so a code only works for the address it was sent to.
    return hashlib.scrypt(code.encode(), salt=f"{user_id} {email}".encode(), n=2**14, r=8, p=5)


def send_code(user: dict, purpose: Purpose):
    code = f"{secrets.randbelow(1_000_000):06}"
    now = int(time.time())
    with closing(connect()) as db, db:
        # A new code replaces the old one, but only once a minute.
        saved = db.execute(
            """
            INSERT INTO codes (userId, purpose, codeHash, sentAt, expires, triesLeft)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (userId, purpose) DO UPDATE
            SET codeHash = excluded.codeHash, sentAt = excluded.sentAt,
                expires = excluded.expires, triesLeft = excluded.triesLeft
            WHERE codes.sentAt <= ?
            """,
            (
                user["id"],
                purpose,
                hash_code(code, user["id"], user["email"]),
                now,
                now + FIFTEEN_MINUTES,
                TRIES,
                now - ONE_MINUTE,
            ),
        ).rowcount
    if not saved:
        raise HTTPException(status_code=429, detail="Wait a minute before asking for another code")

    text = (
        f"Hi {user['username']},\n\n"
        f"Your code is {code}. It works for 15 minutes.\n\n"
        "If you didn't ask for this, you can ignore this email."
    )
    try:
        send_email(user["email"], SUBJECTS[purpose], text)
    except OSError as error:
        print(f"Email not sent: {error}", flush=True)
        raise HTTPException(status_code=502, detail="The email couldn't be sent. Try again in a minute.")


def send_code_later(user: dict, purpose: Purpose):
    # Runs after the website has had its answer, so there's nobody to show an error to.
    try:
        send_code(user, purpose)
    except HTTPException as error:
        print(f"Code not sent: {error.detail}", flush=True)


def check_code(user_id: str, email: str, purpose: Purpose, code: str) -> bool:
    with closing(connect()) as db, db:
        # Use up a try before checking, so lots of guesses at once don't get extra tries.
        row = db.execute(
            """
            UPDATE codes SET triesLeft = triesLeft - 1
            WHERE userId = ? AND purpose = ? AND triesLeft > 0 AND expires > ?
            RETURNING codeHash
            """,
            (user_id, purpose, int(time.time())),
        ).fetchone()

    code_hash = hash_code(code, user_id, email)
    if row is None or not hmac.compare_digest(code_hash, row["codeHash"]):
        return False

    # Each code only works once.
    with closing(connect()) as db, db:
        db.execute("DELETE FROM codes WHERE userId = ? AND purpose = ?", (user_id, purpose))
    return True
