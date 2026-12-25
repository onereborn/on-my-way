# A link for an event, so anyone who opens it can join, even if they aren't friends with the host.
import secrets
import sqlite3
import string
from contextlib import closing

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from accounts import CurrentUser, MaybeUser
from database import connect
from friends import get_status, has_blocked, to_person
from invites import add_copy, check_host, list_weeks

router = APIRouter()

MOST_GUESTS = 200  # Only for joining with a link. The host can still invite more.
LETTERS = string.ascii_letters + string.digits  # Chat apps can cut off anything else at the end.


class JoinEvent(BaseModel):
    everyWeek: bool = False  # For a repeating event, joins every week after this one too.


# ---------- Helpers ----------

# The event the link is for. It looks broken to anyone the host has blocked.
def find_link(db: sqlite3.Connection, code: str, user: dict | None) -> sqlite3.Row:
    event = db.execute(
        """
        SELECT * FROM events
        WHERE id = (SELECT eventId FROM eventLinks WHERE code = ?) AND NOT skipped
        """,
        (code,),
    ).fetchone()
    if event is None or (user and has_blocked(db, event["userId"], user["id"])):
        raise HTTPException(status_code=404, detail="This link doesn't work any more")
    return event


def get_code(db: sqlite3.Connection, event_id: str) -> str | None:
    link = db.execute("SELECT code FROM eventLinks WHERE eventId = ?", (event_id,)).fetchone()
    return link and link["code"]


# Why someone can't join, or None if they can.
def find_problem(db: sqlite3.Connection, event_id: str, user_id: str) -> str | None:
    ids = (event_id, user_id)
    if db.execute(
        "SELECT 1 FROM removedGuests WHERE eventId = ? AND userId = ?", ids
    ).fetchone():
        return "You can't join this event"
    if db.execute("SELECT 1 FROM invites WHERE eventId = ? AND userId = ?", ids).fetchone():
        return None  # Already on the list, so there's room.
    guests = db.execute("SELECT count(*) FROM invites WHERE eventId = ?", (event_id,)).fetchone()
    return "This event is full" if guests[0] >= MOST_GUESTS else None


# ---------- Addresses the website can call ----------

# The code is null when there's no link.
@router.get("/api/events/{event_id}/link")
def get_link(event_id: str, user: CurrentUser):
    with closing(connect()) as db:
        check_host(db, event_id, user["id"])
        return {"code": get_code(db, event_id)}


# Turns the link on. If it's on already, this gives the same one.
@router.post("/api/events/{event_id}/link")
def make_link(event_id: str, user: CurrentUser):
    code = "".join(secrets.choice(LETTERS) for _ in range(12))
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        db.execute(
            "INSERT OR IGNORE INTO eventLinks (eventId, code) VALUES (?, ?)", (event_id, code)
        )
        return {"code": get_code(db, event_id)}


# Turns it off for good. Anyone who's joined stays, and turning it on again makes a new one.
@router.delete("/api/events/{event_id}/link", status_code=204)
def delete_link(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        db.execute("DELETE FROM eventLinks WHERE eventId = ?", (event_id,))


# What the link is for. This works without logging in, so never add the guests, the notes or the
# exact spot.
@router.get("/api/links/{code}")
def open_link(code: str, user: MaybeUser):
    with closing(connect()) as db:
        event = find_link(db, code, user)
        host = db.execute("SELECT * FROM users WHERE id = ?", (event["userId"],)).fetchone()
        invite = user and db.execute(
            "SELECT answer FROM invites WHERE eventId = ? AND userId = ?",
            (event["id"], user["id"]),
        ).fetchone()
        names = ("title", "place", "start", "end", "type")
        return {
            "answer": invite and invite["answer"],  # Null if they aren't on the list yet.
            "host": to_person(host, get_status(db, user["id"], host["id"]) if user else "none"),
            "event": {name: event[name] for name in names if event[name] is not None},
            "repeats": event["seriesId"] is not None,
        }


# Puts the event in their calendar, and answers with its id there.
@router.post("/api/links/{code}/join")
def join_event(code: str, join: JoinEvent, user: CurrentUser):
    # Makes it harder to fill up an event with fake accounts.
    if not user["verified"]:
        raise HTTPException(status_code=403, detail="Confirm your email before joining")

    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So lots of people joining at once can't go over the limit.
        event = find_link(db, code, user)
        event_id = event["id"]
        if event["userId"] == user["id"]:
            raise HTTPException(status_code=400, detail="This is your own event")
        if has_blocked(db, user["id"], event["userId"]):
            raise HTTPException(status_code=403, detail="You've blocked the person hosting this")
        problem = find_problem(db, event_id, user["id"])
        if problem:
            raise HTTPException(status_code=403, detail=problem)

        for week in list_weeks(db, event_id) if join.everyWeek else [event_id]:
            if find_problem(db, week, user["id"]) is None:
                db.execute(
                    "INSERT OR REPLACE INTO invites (eventId, userId, answer) "
                    "VALUES (?, ?, 'accepted')",
                    (week, user["id"]),
                )
                add_copy(db, week, user["id"])
        copy = db.execute(
            "SELECT id FROM events WHERE hostEventId = ? AND userId = ?", (event_id, user["id"])
        ).fetchone()
        return {"id": copy["id"]}
