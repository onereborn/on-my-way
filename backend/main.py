import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, NaiveDatetime, StringConstraints, model_validator

from accounts import CurrentUser, MaybeUser
from accounts import router as accounts_router
from backup import router as backup_router
from blocks import router as blocks_router
from calendar_link import router as calendar_link_router
from database import connect
from deadlines import router as deadlines_router
from free import router as free_router
from friends import find_person, get_status
from friends import router as friends_router
from groups import router as groups_router
from invites import change_event, tidy_invites
from invites import router as invites_router
from leave_alerts import run_alerts
from lifts import router as lifts_router
from links import router as links_router
from meet import router as meet_router
from my_account import router as my_account_router
from my_data import router as my_data_router
from notifications import router as notifications_router
from on_time import router as on_time_router
from places import router as places_router
from progress import router as progress_router
from rain import router as rain_router
from reports import router as reports_router
from routes import TravelMode
from shared_deadlines import router as shared_deadlines_router
from skips import router as skips_router
from suspensions import router as suspensions_router
from timetable import router as timetable_router
from timetable_link import check_link
from timetable_link import router as timetable_link_router
from updates import router as updates_router
from votes import router as votes_router
from ways import get_my_route
from ways import router as ways_router

app = FastAPI(title="OnMyWay", lifespan=run_alerts)
app.include_router(accounts_router)
app.include_router(backup_router)
app.include_router(blocks_router)
app.include_router(calendar_link_router)
app.include_router(deadlines_router)
app.include_router(free_router)
app.include_router(friends_router)
app.include_router(groups_router)
app.include_router(invites_router)
app.include_router(lifts_router)
app.include_router(links_router)
app.include_router(meet_router)
app.include_router(my_account_router)
app.include_router(my_data_router)
app.include_router(notifications_router)
app.include_router(on_time_router)
app.include_router(places_router)
app.include_router(progress_router)
app.include_router(rain_router)
app.include_router(reports_router)
app.include_router(shared_deadlines_router)
app.include_router(skips_router)
app.include_router(suspensions_router)
app.include_router(timetable_router)
app.include_router(timetable_link_router)
app.include_router(updates_router)
app.include_router(votes_router)
app.include_router(ways_router)

SharedWith = Literal["nobody", "friends", "selected"]
EventType = Literal["class", "study", "work", "social", "other"]


class EventDetails(BaseModel):
    title: str
    place: str
    start: NaiveDatetime
    end: NaiveDatetime | None = None
    travelMinutes: int = Field(default=0, ge=0)  # 0 = not set
    readyMinutes: int = Field(default=0, ge=0)  # Not used yet
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_event(self):
        if self.end is not None and self.end <= self.start:
            raise ValueError("The event has to end after it starts")
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        return self


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


# Stricter than EventDetails, which also reads older events
class NewEvent(EventDetails):
    title: Name
    place: Name
    travelMinutes: int = Field(default=0, ge=0, le=10080)  # One week
    readyMinutes: int = Field(default=0, ge=0, le=10080)
    # None = unchanged
    sharedWith: SharedWith | None = None
    type: EventType | None = None
    # "" clears them
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    # "usual" goes back to the one in Settings
    travel: TravelMode | Literal["usual"] | None = None

    @model_validator(mode="after")
    def check_year(self):
        if not 2000 <= self.start.year < 2100:
            raise ValueError("Check the year")
        return self


class AddEvent(NewEvent):
    repeatUntil: date | None = None  # Up to and including this day
    repeatEvery: Literal["day", "weekday", "week", "twoWeeks"] | None = None  # None = week

    @model_validator(mode="after")
    def check_repeat(self):
        if self.repeatEvery is not None and self.repeatUntil is None:
            raise ValueError("Pick the day it stops repeating")
        if self.repeatEvery == "weekday" and self.start.weekday() > 4:
            raise ValueError("It has to start on a weekday to repeat every weekday")
        if self.repeatUntil is not None:
            days = (self.repeatUntil - self.start.date()).days
            if days < 0:
                raise ValueError("The last repeat can't be before the event starts")
            if days > 366:
                raise ValueError("Events can only repeat for up to a year")
        return self


class CalendarEvent(EventDetails):
    id: str
    seriesId: str | None = None  # Shared by every repeat
    travel: TravelMode | None = None  # None = the usual one


class TimedEvent(CalendarEvent):
    end: NaiveDatetime


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                place TEXT NOT NULL,
                start TEXT NOT NULL,
                "end" TEXT,
                travelMinutes INTEGER NOT NULL,
                readyMinutes INTEGER NOT NULL,
                lat REAL,
                lng REAL,
                seriesId TEXT,
                userId TEXT,
                sharedWith TEXT NOT NULL DEFAULT 'nobody',
                type TEXT NOT NULL DEFAULT 'other',
                hostEventId TEXT,
                fileId TEXT,
                notes TEXT,
                skipped INTEGER NOT NULL DEFAULT 0,
                travel TEXT
            )
            """
        )
        # Columns added later
        columns = [row["name"] for row in db.execute("PRAGMA table_info(events)")]
        for column, kind in (
            ("lat", "REAL"),
            ("lng", "REAL"),
            ("seriesId", "TEXT"),
            ("userId", "TEXT"),
            ("sharedWith", "TEXT NOT NULL DEFAULT 'nobody'"),
            ("type", "TEXT NOT NULL DEFAULT 'other'"),
            ("hostEventId", "TEXT"),  # The host's event, if this is a copy
            ("fileId", "TEXT"),  # From a calendar file
            ("notes", "TEXT"),
            ("skipped", "INTEGER NOT NULL DEFAULT 0"),
            ("travel", "TEXT"),
        ):
            if column not in columns:
                db.execute(f"ALTER TABLE events ADD COLUMN {column} {kind}")
        db.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS oneCopyEach
            ON events (hostEventId, userId) WHERE hostEventId IS NOT NULL
            """
        )
        db.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS oneFromFile
            ON events (userId, fileId) WHERE fileId IS NOT NULL
            """
        )


# Adds the host's username
EVENTS_WITH_HOST = """
    SELECT events.*, (
        SELECT username FROM events AS original JOIN users ON users.id = original.userId
        WHERE original.id = events.hostEventId
    ) AS host
    FROM events
"""


def get_my_event(db: sqlite3.Connection, event_id: str, user_id: str) -> sqlite3.Row:
    row = db.execute(
        f"{EVENTS_WITH_HOST} WHERE id = ? AND userId = ?", (event_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return row


def to_event(row: sqlite3.Row) -> dict:
    return {
        name: value
        for name, value in dict(row).items()
        if name not in ("userId", "fileId", "skipped") and value is not None
    }


def to_friends_event(row: sqlite3.Row) -> dict:
    # No travel times or notes, travel times give away where someone lives
    event = {"id": row["id"], "title": "Busy", "start": row["start"], "shared": False}
    if row["end"] is not None:
        event["end"] = row["end"]
    if row["shared"]:
        event |= {name: row[name] for name in ("title", "place", "type")}
        event["shared"] = True
    return event


def check_guest_edit(old: sqlite3.Row, new: NewEvent):
    # Guests can only change the type and how they travel
    if old["hostEventId"] is None:
        return
    before = (
        old["title"].strip(), old["place"].strip(), old["start"], old["end"], old["lat"], old["lng"]
    )
    after = (
        new.title, new.place, to_text(new.start), new.end and to_text(new.end), new.lat, new.lng
    )
    if before != after:
        raise HTTPException(status_code=403, detail=f"Only {old['host']} can change this event")
    if new.notes is not None and new.notes != (old["notes"] or ""):
        raise HTTPException(status_code=403, detail=f"Only {old['host']} can change the notes")
    if new.sharedWith not in (None, "nobody"):
        raise HTTPException(status_code=403, detail=f"Only {old['host']} can share this event")


# How many days after the first one each repeat is
def list_repeats(event: AddEvent) -> list[int]:
    if event.repeatUntil is None:
        return [0]
    days = (event.repeatUntil - event.start.date()).days
    step = {"day": 1, "weekday": 1, "twoWeeks": 14}.get(event.repeatEvery, 7)
    repeats = range(0, days + 1, step)
    if event.repeatEvery == "weekday":
        return [day for day in repeats if (event.start.weekday() + day) % 7 < 5]
    return list(repeats)


# None = unchanged
def to_changes(event: NewEvent) -> dict:
    changes = event.model_dump(exclude={"start", "end"})
    changes["start"] = to_text(event.start)
    changes["end"] = to_text(event.end) if event.end else None
    for name in ("sharedWith", "type", "notes", "travel"):
        if changes[name] is None:
            del changes[name]
    if changes.get("notes") == "":
        changes["notes"] = None
    if changes.get("travel") == "usual":
        changes["travel"] = None
    return changes


create_table()


# Bus searches are limited
SOON = timedelta(days=7)


def to_text(time: NaiveDatetime) -> str:
    return time.isoformat(timespec="minutes")


def leave_by(start: NaiveDatetime, travel_minutes: int) -> NaiveDatetime:
    return start - timedelta(minutes=travel_minutes)


# mode is for events that don't have their own
def find_clashes(
    events: list[TimedEvent], mode: TravelMode, user: dict | None = None
) -> list[dict]:
    clashes = []
    seen = set()
    routes_work = True
    today = datetime.now()
    ordered = sorted(events, key=lambda event: event.start)
    if not ordered:
        return clashes

    previous = ordered[0]
    for event in ordered[1:]:
        gap = int((event.start - previous.end).total_seconds() // 60)
        travel = event.travelMinutes
        how = event.travel or mode

        on_map = previous.lat is not None and event.lat is not None
        is_soon = timedelta(days=-1) < event.start - today < SOON
        if routes_work and gap < 180 and on_map and (is_soon or how != "transit"):
            try:
                start, end = (previous.lat, previous.lng), (event.lat, event.lng)
                route = get_my_route(user, start, end, how, event.start)
                travel = route["minutes"]
            except HTTPException as error:
                # Use the typed minutes, and stop asking if directions are down
                routes_work = error.status_code != 502

        if gap < 0:
            message = f"{event.title} starts before {previous.title} ends."
        elif gap < travel:
            problem = f"it takes {travel} min to get there."
            if how == "transit":  # Includes waiting
                problem = f"you have to leave {travel} min before to get there by bus or train."
            message = f"{previous.title} ends {gap} min before {event.title} starts, but {problem}"
        else:
            message = None

        # Only report a repeating clash once
        clash = (previous.seriesId or previous.id, event.seriesId or event.id, message)
        if message and clash not in seen:
            seen.add(clash)
            clashes.append(
                {
                    "firstId": previous.id,
                    "secondId": event.id,
                    "minutesShort": travel - gap,
                    "message": message,
                }
            )

        if event.end > previous.end:
            previous = event

    return clashes


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/leave-by")
def get_leave_by(event: CalendarEvent):
    leave_time = leave_by(event.start, event.travelMinutes)
    return {"leaveBy": to_text(leave_time)}


@app.post("/api/clashes")
def get_clashes(events: list[TimedEvent], user: MaybeUser, mode: TravelMode = "walk"):
    return {"clashes": find_clashes(events, mode, user)}


@app.get("/api/events")
def list_events(user: CurrentUser, tasks: BackgroundTasks):
    tasks.add_task(check_link, user["id"])
    with closing(connect()) as db:
        rows = db.execute(
            f"{EVENTS_WITH_HOST} WHERE userId = ? AND NOT skipped ORDER BY start", (user["id"],)
        ).fetchall()
    return [to_event(row) for row in rows]


@app.post("/api/events", status_code=201)
def add_event(event: AddEvent, user: CurrentUser):
    repeats = list_repeats(event)
    first_id = str(uuid4())
    series_id = str(uuid4()) if len(repeats) > 1 else None

    # One row per repeat
    rows = []
    for days in repeats:
        later = timedelta(days=days)
        rows.append(
            (
                first_id if days == 0 else str(uuid4()),
                event.title,
                event.place,
                to_text(event.start + later),
                to_text(event.end + later) if event.end else None,
                event.travelMinutes,
                event.readyMinutes,
                event.lat,
                event.lng,
                series_id,
                user["id"],
                event.sharedWith or "nobody",
                event.type or "other",
                event.notes or None,
                None if event.travel == "usual" else event.travel,
            )
        )

    with closing(connect()) as db, db:
        db.executemany(
            """
            INSERT INTO events
                (id, title, place, start, "end", travelMinutes, readyMinutes,
                lat, lng, seriesId, userId, sharedWith, type, notes, travel)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        row = db.execute("SELECT * FROM events WHERE id = ?", (first_id,)).fetchone()
    return to_event(row)


@app.get("/api/people/{username}/events")
def list_friends_events(username: str, user: CurrentUser):
    with closing(connect()) as db:
        person = find_person(db, username, user["id"])
        status = get_status(db, user["id"], person["id"])
        if status not in ("friends", "you"):
            raise HTTPException(
                status_code=403, detail="You can only see the calendars of your friends"
            )
        rows = db.execute(
            """
            SELECT id, title, place, start, "end", type,
                userId = :me OR sharedWith = 'friends' OR hostEventId IN (
                    SELECT id FROM events WHERE userId = :me
                ) OR (
                    sharedWith = 'selected' AND EXISTS (
                        SELECT 1 FROM selectedFriends
                        WHERE selectedFriends.userId = events.userId AND friendId = :me
                    )
                ) AS shared
            FROM events WHERE userId = :them AND NOT skipped ORDER BY start
            """,
            {"me": user["id"], "them": person["id"]},
        ).fetchall()
    return [to_friends_event(row) for row in rows]


@app.delete("/api/events/{event_id}", status_code=204)
def delete_event(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        deleted = db.execute(
            "DELETE FROM events WHERE id = ? AND userId = ?", (event_id, user["id"])
        ).rowcount
        tidy_invites(db)
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Event not found")


@app.delete("/api/series/{series_id}", status_code=204)
def delete_series(series_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        deleted = db.execute(
            "DELETE FROM events WHERE seriesId = ? AND userId = ?", (series_id, user["id"])
        ).rowcount
        tidy_invites(db)
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Repeating event not found")


@app.get("/api/events/{event_id}/trip")
def get_trip(
    event_id: str,
    user: CurrentUser,
    fromLat: float = Query(ge=-90, le=90),
    fromLng: float = Query(ge=-180, le=180),
    mode: TravelMode | None = None,  # None = the event's own, or walking
):
    with closing(connect()) as db:
        row = db.execute(
            "SELECT * FROM events WHERE id = ? AND userId = ?", (event_id, user["id"])
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if row["lat"] is None:
        raise HTTPException(status_code=400, detail="This event has no spot on the map")

    start = datetime.fromisoformat(row["start"])
    here, there = (fromLat, fromLng), (row["lat"], row["lng"])
    route = get_my_route(user, here, there, mode or row["travel"] or "walk", start)
    leave_time = leave_by(start, route["minutes"])
    return {"leaveBy": to_text(leave_time), **route}


@app.put("/api/events/{event_id}")
def edit_event(event_id: str, event: NewEvent, user: CurrentUser):
    with closing(connect()) as db, db:
        check_guest_edit(get_my_event(db, event_id, user["id"]), event)
        change_event(db, event_id, to_changes(event))
        return to_event(get_my_event(db, event_id, user["id"]))


# Applies whatever changed to every repeat
@app.put("/api/events/{event_id}/series")
def edit_series(event_id: str, event: NewEvent, user: CurrentUser):
    with closing(connect()) as db, db:
        old = get_my_event(db, event_id, user["id"])
        if old["seriesId"] is None:
            raise HTTPException(status_code=400, detail="This event doesn't repeat")

        # Ones with their own room or time keep it
        new = to_changes(event)
        changes = {name: value for name, value in new.items() if value != old[name]}
        if changes.keys() & {"place", "lat", "lng"}:
            changes |= {name: new[name] for name in ("place", "lat", "lng")}

        old_start = datetime.fromisoformat(old["start"])
        old_length = old["end"] and datetime.fromisoformat(old["end"]) - old_start
        length = event.end and event.end - event.start
        moved_by = event.start - old_start

        weeks = db.execute(
            "SELECT * FROM events WHERE seriesId = ? AND userId = ?", (old["seriesId"], user["id"])
        ).fetchall()
        for week in weeks:
            start = datetime.fromisoformat(week["start"]) + moved_by
            if length != old_length:
                end = length and start + length
            else:
                end = week["end"] and datetime.fromisoformat(week["end"]) + moved_by
            changes |= {"start": to_text(start), "end": end and to_text(end)}
            change_event(db, week["id"], changes)

        rows = db.execute(
            """
            SELECT * FROM events WHERE seriesId = ? AND userId = ? AND NOT skipped
            ORDER BY start
            """,
            (old["seriesId"], user["id"]),
        ).fetchall()
    return [to_event(row) for row in rows]
