import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, NaiveDatetime, model_validator

from places import router as places_router
from routes import get_route
from routes import router as routes_router

app = FastAPI(title="OnMyWay")
app.include_router(places_router)
app.include_router(routes_router)

DATABASE = Path(__file__).with_name("onmyway.db")


# ---------- What an event looks like ----------

class NewEvent(BaseModel):
    title: str = Field(min_length=1)
    place: str = Field(min_length=1)
    start: NaiveDatetime
    end: NaiveDatetime | None = None
    travelMinutes: int = Field(ge=0)
    readyMinutes: int = Field(ge=0)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_event(self):
        if self.end is not None and self.end <= self.start:
            raise ValueError("end must be after start")
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        return self


class CalendarEvent(NewEvent):
    id: str


class TimedEvent(CalendarEvent):
    end: NaiveDatetime


# ---------- Database ----------

def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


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
                lng REAL
            )
            """
        )
        # Databases made before the map don't have these columns yet.
        columns = [row["name"] for row in db.execute("PRAGMA table_info(events)")]
        for column in ("lat", "lng"):
            if column not in columns:
                db.execute(f"ALTER TABLE events ADD COLUMN {column} REAL")


def to_event(row: sqlite3.Row) -> dict:
    # Leave out anything that was never filled in.
    return {name: value for name, value in dict(row).items() if value is not None}


create_table()


# ---------- Calculations ----------

def to_text(time: NaiveDatetime) -> str:
    return time.isoformat(timespec="minutes")


def leave_by(start: NaiveDatetime, travel_minutes: int, ready_minutes: int) -> NaiveDatetime:
    return start - timedelta(minutes=travel_minutes + ready_minutes)


def find_clashes(events: list[TimedEvent]) -> list[dict]:
    clashes = []
    ordered = sorted(events, key=lambda event: event.start)
    if not ordered:
        return clashes

    previous = ordered[0]
    for event in ordered[1:]:
        gap = int((event.start - previous.end).total_seconds() // 60)
        travel = event.travelMinutes
        
        if gap < 180 and previous.lat is not None and event.lat is not None:
            try:
                travel = get_route(previous.lat, previous.lng, event.lat, event.lng, "walk")["minutes"]
            except HTTPException:
                pass  # No route, so keep the typed-in minutes.

        if gap < 0:
            message = f"{event.title} starts before {previous.title} ends."
        elif gap < travel:
            message = (
                f"{previous.title} ends {gap} min before {event.title} starts, "
                f"but it takes {travel} min to get there."
            )
        else:
            message = None

        if message:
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
    leave_time = leave_by(event.start, event.travelMinutes, event.readyMinutes)
    return {"leaveBy": to_text(leave_time)}


@app.post("/api/clashes")
def get_clashes(events: list[TimedEvent]):
    return {"clashes": find_clashes(events)}


@app.get("/api/events")
def list_events():
    with closing(connect()) as db:
        rows = db.execute("SELECT * FROM events ORDER BY start").fetchall()
    return [to_event(row) for row in rows]


@app.post("/api/events", status_code=201)
def add_event(event: NewEvent):
    event_id = str(uuid4())
    with closing(connect()) as db, db:
        db.execute(
            """
            INSERT INTO events
                (id, title, place, start, "end", travelMinutes, readyMinutes, lat, lng)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                event.title,
                event.place,
                to_text(event.start),
                to_text(event.end) if event.end else None,
                event.travelMinutes,
                event.readyMinutes,
                event.lat,
                event.lng,
            ),
        )
        row = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return to_event(row)


@app.delete("/api/events/{event_id}", status_code=204)
def delete_event(event_id: str):
    with closing(connect()) as db, db:
        deleted = db.execute("DELETE FROM events WHERE id = ?", (event_id,)).rowcount
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Event not found")


@app.get("/api/events/{event_id}/trip")
def get_trip(
    event_id: str,
    fromLat: float = Query(ge=-90, le=90),
    fromLng: float = Query(ge=-180, le=180),
    mode: Literal["walk", "bike", "drive"] = "walk",
):
    with closing(connect()) as db:
        row = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if row["lat"] is None:
        raise HTTPException(status_code=400, detail="This event has no spot on the map")

    route = get_route(fromLat, fromLng, row["lat"], row["lng"], mode)
    start = datetime.fromisoformat(row["start"])
    leave_time = leave_by(start, route["minutes"], row["readyMinutes"])
    return {"leaveBy": to_text(leave_time), **route}

@app.put("/api/events/{event_id}")
def edit_event(event_id: str, event: NewEvent):
    with closing(connect()) as db, db:
        db.execute(
            """
            UPDATE events
            SET title = ?, place = ?, start = ?, "end" = ?,
                travelMinutes = ?, readyMinutes = ?, lat = ?, lng = ?
            WHERE id = ?
            """,
            (
                event.title,
                event.place,
                to_text(event.start),
                to_text(event.end) if event.end else None,
                event.travelMinutes,
                event.readyMinutes,
                event.lat,
                event.lng,
                event_id,
            ),
        )
        row = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return to_event(row)