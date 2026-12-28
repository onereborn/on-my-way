import sqlite3
import time
from contextlib import closing

from fastapi import APIRouter, Depends, HTTPException

from database import connect
from owner import check_key

router = APIRouter(dependencies=[Depends(check_key)], include_in_schema=False)


def find_account(db: sqlite3.Connection, username: str) -> str:
    row = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Nobody has that username")
    return row["id"]


# Friends and guests they already have keep what was shared with them
def stop_account(db: sqlite3.Connection, user_id: str):
    for table in ("sessions", "notificationDevices"):
        db.execute(f"DELETE FROM {table} WHERE userId = ?", (user_id,))
    db.execute("DELETE FROM friendships WHERE fromId = ? AND NOT accepted", (user_id,))
    events = "(SELECT id FROM events WHERE userId = ?)"
    db.execute(f"DELETE FROM eventLinks WHERE eventId IN {events}", (user_id,))
    db.execute(
        f"DELETE FROM invites WHERE answer = 'waiting' AND eventId IN {events}", (user_id,)
    )
    db.execute(
        """
        DELETE FROM deadlineShares WHERE answer = 'waiting' AND deadlineId IN (
            SELECT id FROM deadlines WHERE userId = ?
        )
        """,
        (user_id,),
    )


# reportedAs is what the sender typed, in case the name has changed since
@router.get("/api/reports")
def list_reports():
    with closing(connect()) as db:
        reports = db.execute(
            """
            SELECT reports.username AS reportedAs, about.username, sender.username AS sender,
                reason, details, sentAt, about.suspendedAt IS NOT NULL AS suspended
            FROM reports
            LEFT JOIN users AS about ON about.id = aboutId
            LEFT JOIN users AS sender ON sender.id = fromId
            ORDER BY reports.id
            """
        ).fetchall()
        suspended = db.execute(
            "SELECT username FROM users WHERE suspendedAt IS NOT NULL ORDER BY username"
        ).fetchall()
    return {
        "reports": [{**row, "suspended": bool(row["suspended"])} for row in map(dict, reports)],
        "suspended": [row["username"] for row in suspended],
    }


@router.put("/api/suspended/{username}", status_code=204)
def suspend_account(username: str):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # avoids races
        user_id = find_account(db, username)
        db.execute("UPDATE users SET suspendedAt = ? WHERE id = ?", (int(time.time()), user_id))
        stop_account(db, user_id)


@router.delete("/api/suspended/{username}", status_code=204)
def unsuspend_account(username: str):
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE users SET suspendedAt = NULL WHERE id = ?", (find_account(db, username),)
        )
