import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, NaiveDatetime, model_validator

from places import router as places_router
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

    @model_validator(mode="after")
    def check_end(self):
        if self.end is not None and self.end <= self.start:
            raise ValueError("end must be after start")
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
                readyMinutes INTEGER NOT NULL
            )
            """
        )


def to_event(row: sqlite3.Row) -> dict:
    event = dict(row)
    if event["end"] is None:
        del event["end"]
    return event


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

        if gap < 0:
            message = f"{event.title} starts before {previous.title} ends."
        elif gap < event.travelMinutes:
            message = (
                f"{previous.title} ends {gap} min before {event.title} starts, "
                f"but it takes {event.travelMinutes} min to get there."
            )
        else:
            message = None

        if message:
            clashes.append(
                {
                    "firstId": previous.id,
                    "secondId": event.id,
                    "minutesShort": event.travelMinutes - gap,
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
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                event_id,
                event.title,
                event.place,
                to_text(event.start),
                to_text(event.end) if event.end else None,
                event.travelMinutes,
                event.readyMinutes,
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