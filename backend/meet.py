# Finds places to meet that are about the same trip for everyone. Nobody has to join in, and
# nobody sees where anyone else is coming from.
import math
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from accounts import CurrentUser
from database import connect
from friends import get_status, to_person
from invites import find_shared_event
from places import find_nearby
from routes import TravelMode, find_times
from traffic import drive_minutes
from transit import find_journeys
from ways import get_meters, to_stop

router = APIRouter()

Kind = Literal["cafe", "restaurant", "library", "park", "cinema"]
Spot = tuple[float, float]  # Latitude, then longitude.

# A guess at how long a trip takes, for finding the middle: minutes for each km in a straight
# line, plus parking or waiting for a bus.
GUESSES = {"walk": (16, 0), "bike": (5, 0), "drive": (3, 5), "transit": (6, 10)}
TOO_FAR = 180  # Minutes.
MOST_PEOPLE = 20
MOST_CHOICES = 15  # Only look up real trips to the closest ones.
MOST_ANSWERS = 5
MOST_BUS_SEARCHES = 12  # There's a daily limit. See transit.py.


class Start(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    mode: TravelMode = "walk"


# ---------- Helpers ----------

# Everyone who's said where they're coming from, unless they aren't invited any more or can't go.
def list_starts(db: sqlite3.Connection, event_id: str) -> list[sqlite3.Row]:
    return db.execute(
        """
        SELECT users.*, meetStarts.lat, meetStarts.lng, meetStarts.mode
        FROM meetStarts JOIN users ON users.id = meetStarts.userId
        WHERE eventId = :event AND (
            EXISTS (SELECT 1 FROM events WHERE id = :event AND userId = users.id)
            OR EXISTS (
                SELECT 1 FROM invites
                WHERE eventId = :event AND userId = users.id AND answer != 'declined'
            )
        )
        ORDER BY users.username
        """,
        {"event": event_id},
    ).fetchall()


def guess_minutes(start: sqlite3.Row, spot: Spot) -> float:
    each_km, extra = GUESSES[start["mode"]]
    return get_meters((start["lat"], start["lng"]), spot) / 1000 * each_km + extra


# Starts in the middle, and keeps moving towards whoever has the longest trip.
def find_middle(starts: list[sqlite3.Row]) -> Spot:
    lat = sum(start["lat"] for start in starts) / len(starts)
    lng = sum(start["lng"] for start in starts) / len(starts)
    for step in range(2, 300):
        furthest = max(starts, key=lambda start: guess_minutes(start, (lat, lng)))
        lat += (furthest["lat"] - lat) / step
        lng += (furthest["lng"] - lng) / step
    return round(lat, 3), round(lng, 3)


# How many minutes each person takes to get to each place. None if they can't.
def list_minutes(
    starts: list[sqlite3.Row], places: list[dict], arrive_by: datetime
) -> list[list[int | None]]:
    ends = tuple(to_stop((place["lat"], place["lng"])) for place in places)
    minutes = {}
    for mode in ("walk", "bike", "drive"):
        people = [start for start in starts if start["mode"] == mode]
        if not people:
            continue
        stops = tuple(to_stop((start["lat"], start["lng"])) for start in people)
        for person, trips in zip(people, find_times(stops, ends, mode)):
            minutes[person["id"]] = [
                trip and (drive_minutes(*trip, arrive_by) if mode == "drive" else trip[0])
                for trip in trips
            ]
    for person in starts:
        if person["mode"] == "transit":
            minutes[person["id"]] = [
                find_bus_minutes((person["lat"], person["lng"]), place, arrive_by)
                for place in places
            ]
    return [minutes[start["id"]] for start in starts]


def find_bus_minutes(start: Spot, place: dict, arrive_by: datetime) -> int | None:
    try:
        journey = find_journeys(start, (place["lat"], place["lng"]), arrive_by)[0]
    except HTTPException as error:
        if error.status_code == 404:
            return None
        raise
    leave = datetime.fromisoformat(journey["leaveAt"])
    return int((datetime.fromisoformat(journey["arriveAt"]) - leave).total_seconds() // 60)


# ---------- Addresses the website can call ----------

# Who's said where they're coming from, but not where that is. "mine" is null if you haven't.
@router.get("/api/events/{event_id}/meet")
def get_meet(event_id: str, user: CurrentUser):
    with closing(connect()) as db:
        shared_id = find_shared_event(db, event_id, user["id"])
        starts = list_starts(db, shared_id)
        hidden = {
            row["userId"]
            for row in db.execute("SELECT userId FROM blocks WHERE blockedId = ?", (user["id"],))
        }
        mine = next((start for start in starts if start["id"] == user["id"]), None)
        return {
            "people": [
                to_person(start, get_status(db, user["id"], start["id"]))
                for start in starts
                if start["id"] not in hidden
            ],
            "mine": mine and {"mode": mine["mode"]},
        }


# Say where you're coming from and how. It's rounded to about 1 km before it's saved, so a place
# in the middle can't give away exactly where someone lives.
@router.put("/api/events/{event_id}/meet/mine", status_code=204)
def set_my_start(event_id: str, start: Start, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        shared_id = find_shared_event(db, event_id, user["id"])
        others = [row["id"] for row in list_starts(db, shared_id) if row["id"] != user["id"]]
        if len(others) >= MOST_PEOPLE:
            raise HTTPException(status_code=400, detail="That's the most people this works for")
        db.execute(
            "INSERT OR REPLACE INTO meetStarts VALUES (?, ?, ?, ?, ?)",
            (shared_id, user["id"], round(start.lat, 2), round(start.lng, 2), start.mode),
        )
        # Nobody needs these once the event is over.
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        db.execute(
            "DELETE FROM meetStarts WHERE eventId IN (SELECT id FROM events WHERE start < ?)",
            (yesterday,),
        )


@router.delete("/api/events/{event_id}/meet/mine", status_code=204)
def delete_my_start(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        shared_id = find_shared_event(db, event_id, user["id"])
        db.execute(
            "DELETE FROM meetStarts WHERE eventId = ? AND userId = ?", (shared_id, user["id"])
        )


# Up to five places, fairest first. "minutes" is your own trip and "longest" is the longest
# anyone has. Never add anyone else's, as a few of those would show where they live.
@router.get("/api/events/{event_id}/meet/places")
def list_places(event_id: str, user: CurrentUser, kind: Kind = "cafe"):
    with closing(connect()) as db:
        shared_id = find_shared_event(db, event_id, user["id"])
        starts = list_starts(db, shared_id)
        event = db.execute("SELECT start FROM events WHERE id = ?", (shared_id,)).fetchone()
    ids = [start["id"] for start in starts]
    if user["id"] not in ids:
        raise HTTPException(status_code=400, detail="Say where you're coming from first")
    if len(starts) < 2:
        raise HTTPException(status_code=400, detail="Nobody else has said where they're from yet")

    middle = find_middle(starts)
    if max(guess_minutes(start, middle) for start in starts) > TOO_FAR:
        raise HTTPException(status_code=400, detail="You're all too far apart to meet halfway")
    try:
        places = find_nearby(kind, *middle, 1.5)
        if len(places) < 3:
            places = find_nearby(kind, *middle, 6)
        if not places:
            raise HTTPException(status_code=404, detail="There's nowhere like that in the middle")
        places = sorted(places, key=lambda place: get_meters((place["lat"], place["lng"]), middle))
        choices = MOST_CHOICES
        on_buses = sum(start["mode"] == "transit" for start in starts)
        if on_buses:
            choices = max(1, min(MOST_ANSWERS, MOST_BUS_SEARCHES // on_buses))
        places = places[:choices]
        minutes = list_minutes(starts, places, datetime.fromisoformat(event["start"]))
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="Finding places isn't working right now")

    answers = []
    for number, place in enumerate(places):
        trips = [person[number] for person in minutes]
        if None in trips:
            continue
        # A long trip is worse if someone else has a short one.
        order = max(trips) + (max(trips) - min(trips))
        mine = trips[ids.index(user["id"])]
        answers.append((order, number, {**place, "minutes": mine, "longest": max(trips)}))
    if not answers:
        raise HTTPException(status_code=404, detail="There's nowhere like that in the middle")
    return [answer for *_, answer in sorted(answers)[:MOST_ANSWERS]]
