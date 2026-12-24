# "On my way" and "Running late", for everyone going to an event. Nobody sees anything until you
# press one of them. Never add where someone is or when they set off, as that gives away where
# they live.
import sqlite3
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from accounts import CurrentUser
from database import connect
from friends import get_status, to_person
from invites import find_shared_event

router = APIRouter()


class Update(BaseModel):
    status: Literal["onTheWay", "late", "arrived"] | None  # Null takes it back.
    minutesLate: int | None = Field(default=None, ge=1, le=600)  # Only for "late".

    @model_validator(mode="after")
    def check_minutes(self):
        if self.minutesLate is not None and self.status != "late":
            raise ValueError("Only send minutesLate when they're running late")
        return self


# ---------- Database ----------

def create_table():
    with closing(connect()) as db, db:
        # eventId is always the host's event, not a guest's copy. If the event moves to another
        # time, eventStart doesn't match any more, so old updates stop showing.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS updates (
                eventId TEXT NOT NULL,
                userId TEXT NOT NULL,
                eventStart TEXT NOT NULL,
                status TEXT NOT NULL,
                minutesLate INTEGER,
                saidMinutes INTEGER NOT NULL,
                PRIMARY KEY (eventId, userId)
            )
            """
        )


create_table()


# ---------- Helpers ----------

# Everyone going, with the host first. Leaves out anyone who's blocked the person looking.
def list_going(db: sqlite3.Connection, event_id: str, user_id: str) -> list[sqlite3.Row]:
    return db.execute(
        """
        SELECT users.*, updates.status AS updateStatus, updates.minutesLate
        FROM events JOIN users ON users.id = events.userId
        LEFT JOIN updates ON updates.eventId = ?1 AND updates.userId = users.id
            AND updates.eventStart = events.start
        WHERE (events.id = ?1 OR events.hostEventId = ?1) AND NOT EXISTS (
            SELECT 1 FROM blocks WHERE blocks.userId = users.id AND blockedId = ?2
        )
        ORDER BY events.hostEventId IS NOT NULL, users.username
        """,
        (event_id, user_id),
    ).fetchall()


def find_event_going_to(db: sqlite3.Connection, event_id: str, user_id: str) -> str:
    shared_id = find_shared_event(db, event_id, user_id)
    if user_id not in [person["id"] for person in list_going(db, shared_id, user_id)]:
        raise HTTPException(status_code=403, detail="Say yes to the invite first")
    return shared_id


# Keeps an update right after they've pressed the button. See progress.py.
def follow_update(event: sqlite3.Row, user_id: str, status: str, minutes_late: int):
    if minutes_late and status in ("onTheWay", "leaveNow"):
        new = ("late", minutes_late)
    elif status in ("onTheWay", "arrived"):
        new = (status, None)
    else:
        return  # It's not time to leave yet, so leave it as it is.

    with closing(connect()) as db, db:
        # If they said how late they'd be, believe them until they get there.
        db.execute(
            """
            UPDATE updates SET status = ?1, minutesLate = ?2
            WHERE eventId = ?3 AND userId = ?4 AND eventStart = ?5
                AND status != 'arrived' AND (?1 = 'arrived' OR NOT saidMinutes)
            """,
            (*new, event["hostEventId"] or event["id"], user_id, event["start"]),
        )


# ---------- Addresses the website can call ----------

# Everyone going, and what they've said. The update is null if they haven't said anything.
@router.get("/api/events/{event_id}/updates")
def list_updates(event_id: str, user: CurrentUser):
    with closing(connect()) as db:
        shared_id = find_event_going_to(db, event_id, user["id"])
        going = list_going(db, shared_id, user["id"])
        return [
            {
                **to_person(row, get_status(db, user["id"], row["id"])),
                "update": row["updateStatus"]
                and {"status": row["updateStatus"], "minutesLate": row["minutesLate"]},
            }
            for row in going
        ]


@router.put("/api/events/{event_id}/update", status_code=204)
def set_update(event_id: str, update: Update, user: CurrentUser):
    with closing(connect()) as db, db:
        shared_id = find_event_going_to(db, event_id, user["id"])
        if update.status is None:
            db.execute(
                "DELETE FROM updates WHERE eventId = ? AND userId = ?", (shared_id, user["id"])
            )
            return
        db.execute(
            """
            INSERT OR REPLACE INTO updates
                (eventId, userId, eventStart, status, minutesLate, saidMinutes)
            SELECT id, ?, start, ?, ?, ? FROM events WHERE id = ?
            """,
            (
                user["id"],
                update.status,
                update.minutesLate,
                update.minutesLate is not None,
                shared_id,
            ),
        )
