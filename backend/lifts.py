# Who's driving to an event, and who needs a seat. Only people who are going can see it.
import sqlite3
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from accounts import CurrentUser
from database import connect
from friends import find_person, get_status, has_blocked, to_person
from updates import find_event_going_to

router = APIRouter()


class Drive(BaseModel):
    seats: int = Field(ge=1, le=8)  # For other people, so not the driver's.
    # Like where to meet. Everyone going can see it.
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


# ---------- Helpers ----------

# Everyone going who's driving or wants a lift. Someone whose driver isn't going any more, has
# stopped driving, or has blocked them (or the other way round) needs a seat again.
def list_people(db: sqlite3.Connection, event_id: str) -> list[dict]:
    rows = db.execute(
        """
        SELECT users.*, seats, note, CASE WHEN NOT EXISTS (
            SELECT 1 FROM blocks
            WHERE (blocks.userId = lifts.userId AND blockedId = driverId)
                OR (blocks.userId = driverId AND blockedId = lifts.userId)
        ) THEN driverId END AS driverId
        FROM lifts
        JOIN users ON users.id = lifts.userId
        JOIN events ON events.userId = users.id AND (events.id = ?1 OR events.hostEventId = ?1)
        WHERE lifts.eventId = ?1
        ORDER BY users.username
        """,
        (event_id,),
    ).fetchall()
    people = [dict(row) for row in rows]
    drivers = {person["id"] for person in people if person["seats"]}
    for person in people:
        if person["seats"] or person["driverId"] not in drivers:
            person["driverId"] = None
    return people


def list_riders(people: list[dict], driver_id: str) -> list[dict]:
    return [person for person in people if person["driverId"] == driver_id]


def to_lifts(db: sqlite3.Connection, event_id: str, user_id: str) -> dict:
    people = list_people(db, event_id)
    # Leaves out anyone who's blocked the person looking, but still counts their seat.
    hidden = {
        row["userId"]
        for row in db.execute("SELECT userId FROM blocks WHERE blockedId = ?", (user_id,))
    }

    def show(shown: list[dict]) -> list[dict]:
        return [
            to_person(person, get_status(db, user_id, person["id"]))
            for person in shown
            if person["id"] not in hidden
        ]

    drivers = []
    for driver in people:
        if driver["seats"] and driver["id"] not in hidden:
            riders = list_riders(people, driver["id"])
            drivers.append(
                {
                    **show([driver])[0],
                    "seats": driver["seats"],
                    "seatsLeft": max(0, driver["seats"] - len(riders)),
                    "note": driver["note"] or "",
                    "riders": show(riders),
                }
            )
    needs_seat = [
        person for person in people if not person["seats"] and person["driverId"] is None
    ]
    return {"drivers": drivers, "needSeat": show(needs_seat)}


def save(db: sqlite3.Connection, event_id: str, user_id: str, seats=0, note=None, driver_id=None):
    db.execute(
        "INSERT OR REPLACE INTO lifts (eventId, userId, seats, note, driverId) "
        "VALUES (?, ?, ?, ?, ?)",
        (event_id, user_id, seats, note, driver_id),
    )


# Their riders need a seat again.
def stop_driving(db: sqlite3.Connection, event_id: str, driver_id: str):
    db.execute(
        "UPDATE lifts SET driverId = NULL WHERE eventId = ? AND driverId = ?",
        (event_id, driver_id),
    )


# ---------- Addresses the website can call ----------

@router.get("/api/events/{event_id}/lifts")
def get_lifts(event_id: str, user: CurrentUser):
    with closing(connect()) as db:
        shared_id = find_event_going_to(db, event_id, user["id"])
        return to_lifts(db, shared_id, user["id"])


# "I'm driving". Send it again to change the seats or the note.
@router.put("/api/events/{event_id}/lifts/drive")
def offer_seats(event_id: str, drive: Drive, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So nobody can take a seat halfway through.
        shared_id = find_event_going_to(db, event_id, user["id"])
        taken = len(list_riders(list_people(db, shared_id), user["id"]))
        if taken > drive.seats:
            raise HTTPException(
                status_code=400, detail=f"{taken} people already have a seat, so take one off first"
            )
        save(db, shared_id, user["id"], seats=drive.seats, note=drive.note or None)
        return to_lifts(db, shared_id, user["id"])


# "I need a seat". This gives up the one they had, or stops them driving.
@router.put("/api/events/{event_id}/lifts/ride")
def ask_for_seat(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        shared_id = find_event_going_to(db, event_id, user["id"])
        stop_driving(db, shared_id, user["id"])
        save(db, shared_id, user["id"])
        return to_lifts(db, shared_id, user["id"])


# "I don't need a lift any more", or "I'm not driving any more".
@router.delete("/api/events/{event_id}/lifts/mine", status_code=204)
def leave_lifts(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        shared_id = find_event_going_to(db, event_id, user["id"])
        stop_driving(db, shared_id, user["id"])
        db.execute("DELETE FROM lifts WHERE eventId = ? AND userId = ?", (shared_id, user["id"]))


# Takes a seat in someone's car, or swaps to it from another one.
@router.put("/api/events/{event_id}/lifts/drivers/{username}")
def take_seat(event_id: str, username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So two people can't take the last seat.
        shared_id = find_event_going_to(db, event_id, user["id"])
        driver_id = find_person(db, username, user["id"])["id"]
        people = list_people(db, shared_id)
        driver = next((person for person in people if person["id"] == driver_id), None)
        if driver is None or not driver["seats"]:
            raise HTTPException(status_code=404, detail="They aren't driving")
        if driver_id == user["id"]:
            raise HTTPException(status_code=400, detail="You're the one driving")
        if has_blocked(db, user["id"], driver_id):
            raise HTTPException(status_code=403, detail=f"You've blocked {driver['username']}")
        riders = [rider["id"] for rider in list_riders(people, driver_id)]
        if user["id"] not in riders and len(riders) >= driver["seats"]:
            raise HTTPException(status_code=409, detail="That car is full now")
        stop_driving(db, shared_id, user["id"])
        save(db, shared_id, user["id"], driver_id=driver_id)
        return to_lifts(db, shared_id, user["id"])


# For the driver, to take someone out of their car. They'll need a seat again.
@router.delete("/api/events/{event_id}/lifts/riders/{username}", status_code=204)
def remove_rider(event_id: str, username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        shared_id = find_event_going_to(db, event_id, user["id"])
        rider = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        removed = rider and db.execute(
            """
            UPDATE lifts SET driverId = NULL
            WHERE eventId = ? AND userId = ? AND driverId = ?
            """,
            (shared_id, rider["id"], user["id"]),
        ).rowcount
        if not removed:
            raise HTTPException(status_code=404, detail="They aren't in your car")
