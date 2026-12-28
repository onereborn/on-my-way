import sqlite3
import time
from contextlib import closing
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, StringConstraints

from accounts import CurrentUser, Username
from database import connect
from emails import send_email
from settings import get_setting

router = APIRouter()

ONE_DAY = 60 * 60 * 24
MOST_REPORTS = 10  # Per person per day
MOST_EMAILS = 30  # Per day for everyone, as login codes come from the same address

Reason = Literal["spam", "bullying", "inappropriate", "pretending", "other"]
REASONS = {
    "spam": "Spam",
    "bullying": "Bullying or harassment",
    "inappropriate": "Something inappropriate",
    "pretending": "Pretending to be someone else",
    "other": "Something else",
}


class Report(BaseModel):
    username: Username
    reason: Reason
    details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


def create_table():
    with closing(connect()) as db, db:
        # aboutId is empty if nobody had that username, and fromId if the sender's account is gone
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY,
                fromId TEXT,
                aboutId TEXT,
                username TEXT NOT NULL,
                reason TEXT NOT NULL,
                details TEXT NOT NULL,
                sentAt INTEGER NOT NULL
            )
            """
        )


create_table()


# To the app's own email address. The report is already saved if this doesn't work
def email_report(sender: str, report: Report, found: bool):
    text = f"{sender} reported {report.username}.\n\nReason: {REASONS[report.reason]}\n"
    if not found:
        text += "Nobody has that username at the moment.\n"
    if report.details:
        text += f"\nWhat they said:\n{report.details}\n"
    text += "\nTo see every report or suspend someone, run backend/see_reports.py\n"
    try:
        send_email(get_setting("EMAIL_ADDRESS"), f"Report about {report.username}", text)
    except OSError as error:
        print(f"Report not emailed: {error}", flush=True)


def forget_reports(db: sqlite3.Connection, user_id: str):
    db.execute("DELETE FROM reports WHERE aboutId = ?", (user_id,))
    # What they reported still matters after they've gone
    db.execute("UPDATE reports SET fromId = NULL WHERE fromId = ?", (user_id,))


# The person isn't told. The answer is the same if they've blocked the sender or don't exist,
# so this can't be used to find out
@router.post("/api/reports", status_code=204)
def report_someone(report: Report, user: CurrentUser, background: BackgroundTasks):
    if report.username.lower() == user["username"].lower():
        raise HTTPException(status_code=400, detail="You can't report yourself")
    now = int(time.time())
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # keeps to the limit
        mine, everyone = db.execute(
            "SELECT count(CASE WHEN fromId = ? THEN 1 END), count(*) FROM reports WHERE sentAt > ?",
            (user["id"], now - ONE_DAY),
        ).fetchone()
        if mine >= MOST_REPORTS:
            raise HTTPException(
                status_code=429, detail="You've sent a lot of reports today. Try again tomorrow"
            )
        person = db.execute(
            "SELECT id, username FROM users WHERE username = ?", (report.username,)
        ).fetchone()
        db.execute(
            """
            INSERT INTO reports (fromId, aboutId, username, reason, details, sentAt)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                person and person["id"],
                report.username,  # As typed, as the sender can download this
                report.reason,
                report.details,
                now,
            ),
        )
    if everyone < MOST_EMAILS:
        background.add_task(email_report, user["username"], report, person is not None)
