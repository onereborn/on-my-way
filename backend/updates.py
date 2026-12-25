# No locations or leaving times here, they give away where someone lives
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
    status: Literal["onTheWay", "late", "arrived"] | None  # None clears it
    minutesLate: int | None = Field(default=None, ge=1, le=600)

    @model_validator(mode="after")
    def check_minutes(self):
        if self.minutesLate is not None and self.status != "late":
            raise ValueError("Only send minutesLate when they're running late")
        return self


def create_table():
    with closing(connect()) as db, db:
        # eventId is the host's event. Updates are ignored if its start changes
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


# Host first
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


def follow_update(event: sqlite3.Row, user_id: str, status: str, minutes_late: int):
    if minutes_late and status in ("onTheWay", "leaveNow"):
        new = ("late", minutes_late)
    elif status in ("onTheWay", "arrived"):
        new = (status, None)
    else:
        return  # Not time to leave yet

    with closing(connect()) as db, db:
        # Keep what they typed until they arrive
        db.execute(
            """
            UPDATE updates SET status = ?1, minutesLate = ?2
            WHERE eventId = ?3 AND userId = ?4 AND eventStart = ?5
                AND status != 'arrived' AND (?1 = 'arrived' OR NOT saidMinutes)
            """,
            (*new, event["hostEventId"] or event["id"], user_id, event["start"]),
        )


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
