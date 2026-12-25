import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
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
from invites import router as invites_router
from invites import tidy_invites
from links import router as links_router
from my_account import router as my_account_router
from places import router as places_router
from progress import router as progress_router
from rain import router as rain_router
from routes import TravelMode
from skips import router as skips_router
from timetable import router as timetable_router
from updates import router as updates_router
from ways import get_my_route
from ways import router as ways_router

app = FastAPI(title="OnMyWay")
app.include_router(accounts_router)
app.include_router(backup_router)
app.include_router(blocks_router)
app.include_router(calendar_link_router)
app.include_router(deadlines_router)
app.include_router(free_router)
app.include_router(friends_router)
app.include_router(groups_router)
app.include_router(invites_router)
app.include_router(links_router)
app.include_router(my_account_router)
app.include_router(places_router)
app.include_router(progress_router)
app.include_router(rain_router)
app.include_router(skips_router)
app.include_router(timetable_router)
app.include_router(updates_router)
app.include_router(ways_router)

SharedWith = Literal["nobody", "friends", "selected"]
EventType = Literal["class", "study", "work", "social", "other"]


# ---------- What an event looks like ----------

class EventDetails(BaseModel):
    title: str
    place: str
    start: NaiveDatetime
    end: NaiveDatetime | None = None
    travelMinutes: int = Field(default=0, ge=0)  # 0 means nobody has filled it in.
    readyMinutes: int = Field(default=0, ge=0)  # Saved for later, not used yet.
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_event(self):
        if self.end is not None and self.end <= self.start:
            raise ValueError("The event has to end after it starts")
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        return self


# Spaces at the ends don't count, so a name can't be only spaces.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


# Saving an event is stricter than reading one, so events saved before these rules still work.
class NewEvent(EventDetails):
    title: Name
    place: Name
    travelMinutes: int = Field(default=0, ge=0, le=10080)  # Up to a week.
    readyMinutes: int = Field(default=0, ge=0, le=10080)
    # Leave these out to keep an event as it was.
    sharedWith: SharedWith | None = None  # Who can see what it is.
    type: EventType | None = None
    # Like what to bring. Everyone invited can see them. Send "" to clear them.
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None

    @model_validator(mode="after")
    def check_year(self):
        if not 2000 <= self.start.year < 2100:
            raise ValueError("Check the year")
        return self


class AddEvent(NewEvent):
    repeatUntil: date | None = None  # Repeats every week, up to this day.

    @model_validator(mode="after")
    def check_repeat(self):
        if self.repeatUntil is not None:
            days = (self.repeatUntil - self.start.date()).days
            if days < 0:
                raise ValueError("The last repeat can't be before the event starts")
            if days > 366:
                raise ValueError("Events can only repeat for up to a year")
        return self


class CalendarEvent(EventDetails):
    id: str
    seriesId: str | None = None  # The same for every repeat of an event.


class TimedEvent(CalendarEvent):
    end: NaiveDatetime


# ---------- Database ----------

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
                skipped INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        # Older databases don't have these columns yet.
        columns = [row["name"] for row in db.execute("PRAGMA table_info(events)")]
        for column, kind in (
            ("lat", "REAL"),
            ("lng", "REAL"),
            ("seriesId", "TEXT"),
            ("userId", "TEXT"),  # Whose event it is.
            ("sharedWith", "TEXT NOT NULL DEFAULT 'nobody'"),
            ("type", "TEXT NOT NULL DEFAULT 'other'"),
            ("hostEventId", "TEXT"),  # The event this is a copy of, if you were invited to it.
            ("fileId", "TEXT"),  # Only for events that came from a calendar file.
            ("notes", "TEXT"),
            ("skipped", "INTEGER NOT NULL DEFAULT 0"),  # See skips.py.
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


# Also finds who invited you, for events that came from an invite.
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
    # Leave out whose it is, and anything that was never filled in.
    return {
        name: value
        for name, value in dict(row).items()
        if name not in ("userId", "fileId", "skipped") and value is not None
    }


def to_friends_event(row: sqlite3.Row) -> dict:
    # What a friend sees. They always see when you're busy, but only see what it is if
    # you've shared it. Never add travel times here, as they give away where you live. Notes are
    # only for people who are invited.
    event = {"id": row["id"], "title": "Busy", "start": row["start"], "shared": False}
    if row["end"] is not None:
        event["end"] = row["end"]
    if row["shared"]:
        event |= {name: row[name] for name in ("title", "place", "type")}
        event["shared"] = True
    return event


def check_guest_edit(old: sqlite3.Row, new: NewEvent):
    # If you were invited, you can change its type, but the rest is up to the host.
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


# The parts of an event you can change. Anything left out stays as it was.
def to_changes(event: NewEvent) -> dict:
    changes = event.model_dump(exclude={"start", "end"})
    changes["start"] = to_text(event.start)
    changes["end"] = to_text(event.end) if event.end else None
    for name in ("sharedWith", "type", "notes"):
        if changes[name] is None:
            del changes[name]
    if changes.get("notes") == "":
        changes["notes"] = None
    return changes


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


create_table()


# ---------- Calculations ----------

# Only look up buses and trains this close to an event, as we can't do too many searches.
SOON = timedelta(days=7)


def to_text(time: NaiveDatetime) -> str:
    return time.isoformat(timespec="minutes")


def leave_by(start: NaiveDatetime, travel_minutes: int) -> NaiveDatetime:
    return start - timedelta(minutes=travel_minutes)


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

        on_map = previous.lat is not None and event.lat is not None
        is_soon = timedelta(days=-1) < event.start - today < SOON
        if routes_work and gap < 180 and on_map and (is_soon or mode != "transit"):
            try:
                start, end = (previous.lat, previous.lng), (event.lat, event.lng)
                route = get_my_route(user, start, end, mode, event.start)
                travel = route["minutes"]
            except HTTPException as error:
                # No route, so keep the typed-in minutes. If directions are down, don't wait
                # for them to fail again for every other event.
                routes_work = error.status_code != 502

        if gap < 0:
            message = f"{event.title} starts before {previous.title} ends."
        elif gap < travel:
            problem = f"it takes {travel} min to get there."
            if mode == "transit":  # They might have to wait for it, or get there early.
                problem = f"you have to leave {travel} min before to get there by bus or train."
            message = f"{previous.title} ends {gap} min before {event.title} starts, but {problem}"
        else:
            message = None

        # Two repeating events clash every week, so only say it once.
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


# ---------- Addresses the website can call ----------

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
def list_events(user: CurrentUser):
    with closing(connect()) as db:
        rows = db.execute(
            f"{EVENTS_WITH_HOST} WHERE userId = ? AND NOT skipped ORDER BY start", (user["id"],)
        ).fetchall()
    return [to_event(row) for row in rows]


@app.post("/api/events", status_code=201)
def add_event(event: AddEvent, user: CurrentUser):
    repeats = 0
    if event.repeatUntil is not None:
        repeats = (event.repeatUntil - event.start.date()).days // 7
    first_id = str(uuid4())
    series_id = str(uuid4()) if repeats else None

    # One row for each week, so every repeat can be edited or deleted by itself.
    rows = []
    for week in range(repeats + 1):
        later = timedelta(weeks=week)
        rows.append(
            (
                first_id if week == 0 else str(uuid4()),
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
            )
        )

    with closing(connect()) as db, db:
        db.executemany(
            """
            INSERT INTO events
                (id, title, place, start, "end", travelMinutes, readyMinutes,
                lat, lng, seriesId, userId, sharedWith, type, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        row = db.execute("SELECT * FROM events WHERE id = ?", (first_id,)).fetchone()
    return to_event(row)


# A friend's calendar. Events they haven't shared with you only say "Busy".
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
    mode: TravelMode = "walk",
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
    route = get_my_route(user, here, there, mode, start)
    leave_time = leave_by(start, route["minutes"])
    return {"leaveBy": to_text(leave_time), **route}


@app.put("/api/events/{event_id}")
def edit_event(event_id: str, event: NewEvent, user: CurrentUser):
    with closing(connect()) as db, db:
        check_guest_edit(get_my_event(db, event_id, user["id"]), event)
        change_event(db, event_id, to_changes(event))
        return to_event(get_my_event(db, event_id, user["id"]))


# Changes every week of a repeating event. Send one week the way you want it, and whatever
# you changed is changed in the other weeks too.
@app.put("/api/events/{event_id}/series")
def edit_series(event_id: str, event: NewEvent, user: CurrentUser):
    with closing(connect()) as db, db:
        old = get_my_event(db, event_id, user["id"])
        if old["seriesId"] is None:
            raise HTTPException(status_code=400, detail="This event doesn't repeat")

        # Only copy what's different, so a week with its own room or time keeps it.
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
