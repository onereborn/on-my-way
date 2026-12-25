import sqlite3
from contextlib import closing

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from accounts import CurrentUser
from database import connect
from friends import find_friends, find_person, get_status, to_person

router = APIRouter()


class SendInvites(BaseModel):
    usernames: list[str] = Field(min_length=1, max_length=100)


# ---------- Database ----------

def create_table():
    with closing(connect()) as db, db:
        # Saying yes puts a copy of the event in their calendar (see hostEventId in main.py).
        # The answer is waiting, accepted or declined.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS invites (
                eventId TEXT NOT NULL,
                userId TEXT NOT NULL,
                answer TEXT NOT NULL DEFAULT 'waiting',
                PRIMARY KEY (eventId, userId)
            )
            """
        )
        # See links.py. An event can only have one link.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS eventLinks (
                eventId TEXT PRIMARY KEY,
                code TEXT NOT NULL UNIQUE
            )
            """
        )
        # Someone the host took off the list can't use the link to get back in.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS removedGuests (
                eventId TEXT NOT NULL,
                userId TEXT NOT NULL,
                PRIMARY KEY (eventId, userId)
            )
            """
        )
        # See votes.py.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS voteOptions (
                id TEXT PRIMARY KEY,
                eventId TEXT NOT NULL,
                position INTEGER NOT NULL,
                start TEXT,
                "end" TEXT,
                place TEXT,
                lat REAL,
                lng REAL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS votes (
                optionId TEXT NOT NULL,
                userId TEXT NOT NULL,
                PRIMARY KEY (optionId, userId)
            )
            """
        )
        # See lifts.py. A driver has seats. Anyone else is after one, until they have a driver.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS lifts (
                eventId TEXT NOT NULL,
                userId TEXT NOT NULL,
                seats INTEGER NOT NULL DEFAULT 0,
                note TEXT,
                driverId TEXT,
                PRIMARY KEY (eventId, userId)
            )
            """
        )
        # See meet.py. This is only ever roughly where they're coming from.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS meetStarts (
                eventId TEXT NOT NULL,
                userId TEXT NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                mode TEXT NOT NULL,
                PRIMARY KEY (eventId, userId)
            )
            """
        )


create_table()


# ---------- Helpers ----------

# Run this after deleting any events.
def tidy_invites(db: sqlite3.Connection):
    # The event is gone, so take it out of the calendars of everyone who was going.
    db.execute(
        """
        DELETE FROM events
        WHERE hostEventId IS NOT NULL AND hostEventId NOT IN (SELECT id FROM events)
        """
    )
    tables = ("invites", "eventLinks", "removedGuests", "voteOptions", "meetStarts", "lifts")
    for table in tables:
        db.execute(f"DELETE FROM {table} WHERE eventId NOT IN (SELECT id FROM events)")
    db.execute("DELETE FROM votes WHERE optionId NOT IN (SELECT id FROM voteOptions)")
    # Someone deleted their copy, so they aren't going any more.
    db.execute(
        """
        UPDATE invites SET answer = 'declined'
        WHERE answer = 'accepted' AND NOT EXISTS (
            SELECT 1 FROM events
            WHERE hostEventId = invites.eventId AND events.userId = invites.userId
        )
        """
    )
    # Nor do they need to say if they're running late (see updates.py).
    db.execute(
        """
        DELETE FROM updates WHERE NOT EXISTS (
            SELECT 1 FROM events
            WHERE updates.eventId IN (events.id, hostEventId) AND events.userId = updates.userId
        )
        """
    )


def check_host(db: sqlite3.Connection, event_id: str, user_id: str):
    event = db.execute(
        "SELECT hostEventId FROM events WHERE id = ? AND userId = ?", (event_id, user_id)
    ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if event["hostEventId"] is not None:
        raise HTTPException(
            status_code=403, detail="Only the person who made this event can invite people"
        )


def find_shared_event(db: sqlite3.Connection, event_id: str, user_id: str) -> str:
    # A guest's calendar has a copy of the event, so this finds the one the copy came from.
    # Only the host and the people invited can see it.
    event = db.execute(
        """
        SELECT id FROM events
        WHERE id = COALESCE(
            (SELECT hostEventId FROM events WHERE id = :event AND userId = :me), :event
        ) AND (
            userId = :me
            OR EXISTS (SELECT 1 FROM invites WHERE eventId = events.id AND userId = :me)
        )
        """,
        {"event": event_id, "me": user_id},
    ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event["id"]


def list_guests(db: sqlite3.Connection, event_id: str, user_id: str) -> list[dict]:
    # Leaves out anyone who's blocked the person looking.
    rows = db.execute(
        """
        SELECT users.*, invites.answer FROM invites JOIN users ON users.id = invites.userId
        WHERE invites.eventId = ? AND NOT EXISTS (
            SELECT 1 FROM blocks WHERE userId = users.id AND blockedId = ?
        )
        ORDER BY users.username
        """,
        (event_id, user_id),
    ).fetchall()
    # Guests might not know each other, so say how each one knows the person looking.
    return [
        {**to_person(row, get_status(db, user_id, row["id"])), "answer": row["answer"]}
        for row in rows
    ]


def add_invites(
    db: sqlite3.Connection, event_ids: list[str], host_id: str, usernames: list[str]
):
    db.execute("BEGIN IMMEDIATE")  # So nobody can block them halfway through.
    friend_ids = find_friends(db, host_id, usernames)
    pairs = [(event_id, friend_id) for event_id in event_ids for friend_id in friend_ids]
    # Someone who's already invited keeps their answer.
    db.executemany("INSERT OR IGNORE INTO invites (eventId, userId) VALUES (?, ?)", pairs)
    db.executemany("DELETE FROM removedGuests WHERE eventId = ? AND userId = ?", pairs)


# Says whether they were invited.
def remove_guest(db: sqlite3.Connection, event_id: str, user_id: str) -> bool:
    ids = (event_id, user_id)
    removed = db.execute("DELETE FROM invites WHERE eventId = ? AND userId = ?", ids).rowcount
    if removed:
        db.execute("INSERT OR IGNORE INTO removedGuests (eventId, userId) VALUES (?, ?)", ids)
        delete_copy(db, event_id, user_id)
    return removed == 1


def answer_invite(db: sqlite3.Connection, event_id: str, user_id: str, answer: str):
    changed = db.execute(
        "UPDATE invites SET answer = ? WHERE eventId = ? AND userId = ?",
        (answer, event_id, user_id),
    ).rowcount
    if not changed:
        raise HTTPException(status_code=404, detail="That invite isn't there any more")


def change_event(db: sqlite3.Connection, event_id: str, changes: dict):
    columns = ", ".join(f'"{name}" = :{name}' for name in changes)
    db.execute(f"UPDATE events SET {columns} WHERE id = :id", {**changes, "id": event_id})
    # Everyone who said yes to an invite has a copy, so change those too.
    db.execute(
        """
        UPDATE events
        SET (title, place, start, "end", lat, lng, notes) =
            (SELECT title, place, start, "end", lat, lng, notes FROM events WHERE id = ?1)
        WHERE hostEventId = ?1
        """,
        (event_id,),
    )


def add_copy(db: sqlite3.Connection, event_id: str, user_id: str):
    # Does nothing if they said yes before, as you can only have one copy each.
    db.execute(
        """
        INSERT OR IGNORE INTO events
            (id, title, place, start, "end", travelMinutes, readyMinutes,
            lat, lng, userId, type, hostEventId, notes, skipped)
        SELECT lower(hex(randomblob(16))), title, place, start, "end", 0, 0,
            lat, lng, ?, type, id, notes, skipped
        FROM events WHERE id = ?
        """,
        (user_id, event_id),
    )


def delete_copy(db: sqlite3.Connection, event_id: str, user_id: str):
    db.execute("DELETE FROM events WHERE hostEventId = ? AND userId = ?", (event_id, user_id))
    for table in ("updates", "meetStarts", "lifts"):
        db.execute(f"DELETE FROM {table} WHERE eventId = ? AND userId = ?", (event_id, user_id))


def to_invite(row: sqlite3.Row, status: str) -> dict:
    # Never add travel times here, as they give away where the other person lives.
    names = ("id", "title", "place", "start", "end", "lat", "lng", "type", "seriesId", "notes")
    event = {name: row["event_" + name] for name in names}
    return {
        "answer": row["answer"],
        "host": to_person(row, status),
        "event": {name: value for name, value in event.items() if value is not None},
    }


def list_weeks(db: sqlite3.Connection, event_id: str) -> list[str]:
    # This week of a repeating event and every week after it.
    rows = db.execute(
        """
        SELECT later.id FROM events AS this JOIN events AS later
        ON later.seriesId = this.seriesId AND later.userId = this.userId
            AND later.start >= this.start
        WHERE this.id = ?
        ORDER BY later.start
        """,
        (event_id,),
    ).fetchall()
    if not rows:
        raise HTTPException(status_code=400, detail="This event doesn't repeat")
    return [row["id"] for row in rows]


def list_invited_weeks(db: sqlite3.Connection, event_id: str, user_id: str) -> list[str]:
    invited = {
        row["eventId"]
        for row in db.execute("SELECT eventId FROM invites WHERE userId = ?", (user_id,))
    }
    if event_id not in invited:
        raise HTTPException(status_code=404, detail="That invite isn't there any more")
    return [week for week in list_weeks(db, event_id) if week in invited]


# ---------- Addresses the website can call ----------

# The invites you've been sent, with your answers.
@router.get("/api/invites")
def list_invites(user: CurrentUser):
    with closing(connect()) as db:
        rows = db.execute(
            """
            SELECT users.*, invites.answer,
                events.id AS event_id, title AS event_title, place AS event_place,
                start AS event_start, "end" AS event_end, lat AS event_lat, lng AS event_lng,
                type AS event_type, seriesId AS event_seriesId, notes AS event_notes
            FROM invites
            JOIN events ON events.id = invites.eventId
            JOIN users ON users.id = events.userId
            WHERE invites.userId = ? AND NOT events.skipped
            ORDER BY start
            """,
            (user["id"],),
        ).fetchall()
        # They might not be friends with the host, if they joined with a link.
        return [to_invite(row, get_status(db, user["id"], row["id"])) for row in rows]


@router.post("/api/invites/{event_id}/accept", status_code=204)
def accept_invite(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        answer_invite(db, event_id, user["id"], "accepted")
        add_copy(db, event_id, user["id"])


# This works after saying yes too, and takes the event out of your calendar.
@router.post("/api/invites/{event_id}/decline", status_code=204)
def decline_invite(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        answer_invite(db, event_id, user["id"], "declined")
        delete_copy(db, event_id, user["id"])


# These two answer for this week and every week after it that you're invited to.
@router.post("/api/invites/{event_id}/series/accept", status_code=204)
def accept_every_week(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        for week in list_invited_weeks(db, event_id, user["id"]):
            answer_invite(db, week, user["id"], "accepted")
            add_copy(db, week, user["id"])


@router.post("/api/invites/{event_id}/series/decline", status_code=204)
def decline_every_week(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        for week in list_invited_weeks(db, event_id, user["id"]):
            answer_invite(db, week, user["id"], "declined")
            delete_copy(db, week, user["id"])


# Who's invited, with their answers. The host and everyone who's invited can see it.
@router.get("/api/events/{event_id}/invites")
def get_guests(event_id: str, user: CurrentUser):
    with closing(connect()) as db:
        return list_guests(db, find_shared_event(db, event_id, user["id"]), user["id"])


@router.post("/api/events/{event_id}/invites", status_code=201)
def send_invites(event_id: str, invites: SendInvites, user: CurrentUser):
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        add_invites(db, [event_id], user["id"], invites.usernames)
        return list_guests(db, event_id, user["id"])


# Invites them to this week and every week after it. Answers with the guest list for this week.
@router.post("/api/events/{event_id}/series/invites", status_code=201)
def invite_every_week(event_id: str, invites: SendInvites, user: CurrentUser):
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        add_invites(db, list_weeks(db, event_id), user["id"], invites.usernames)
        return list_guests(db, event_id, user["id"])


@router.delete("/api/events/{event_id}/invites/{username}", status_code=204)
def take_back_invite(event_id: str, username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        person = find_person(db, username, user["id"])
        if not remove_guest(db, event_id, person["id"]):
            raise HTTPException(status_code=404, detail="They aren't invited")


# Takes back their invites to this week and every week after it.
@router.delete("/api/events/{event_id}/series/invites/{username}", status_code=204)
def take_back_every_week(event_id: str, username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        person = find_person(db, username, user["id"])
        weeks = list_weeks(db, event_id)
        if not any([remove_guest(db, week, person["id"]) for week in weeks]):
            raise HTTPException(status_code=404, detail="They aren't invited")
