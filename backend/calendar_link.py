# Private .ics link for Google and Apple Calendar
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response
from pydantic import BaseModel, Field

from accounts import CurrentUser
from calendar_file import find_zone
from database import connect
from timetable_link import check_link

router = APIRouter()


class CalendarLink(BaseModel):
    zone: str = Field(max_length=100)  # e.g. Europe/London


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS calendarLinks (
                userId TEXT PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                zone TEXT NOT NULL
            )
            """
        )


create_table()


# Escape special characters
def escape(text: str) -> str:
    text = re.sub(r"([\\;,])", r"\\\1", text)
    text = re.sub(r"\r\n?|\n", r"\\n", text)
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)


# Max 75 bytes a line
def fold(line: str) -> str:
    lines, length = [""], 0
    for character in line:
        size = len(character.encode())
        if length + size > 75:
            lines.append(" ")
            length = 1
        lines[-1] += character
        length += size
    return "\r\n".join(lines)


# UTC, so every calendar app shows the same time
def to_utc(text: str, zone: ZoneInfo) -> str:
    local = datetime.fromisoformat(text).replace(tzinfo=zone)
    return local.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def write_event(event: sqlite3.Row, zone: ZoneInfo) -> list[str]:
    start, end = to_utc(event["start"], zone), event["end"] and to_utc(event["end"], zone)
    lines = [f"DTSTART:{start}", f"SUMMARY:{escape(event['title'])}"]
    if end and end > start:  # Clock changes can put the end before the start
        lines.append(f"DTEND:{end}")
    if event["place"]:
        lines.append(f"LOCATION:{escape(event['place'])}")
    if event["lat"] is not None:
        lines.append(f"GEO:{event['lat']:.6f};{event['lng']:.6f}")
    return lines


def write_deadline(deadline: sqlite3.Row, zone: ZoneInfo) -> list[str]:
    day, at = deadline["dueDate"], deadline["dueTime"]
    if at:
        start = f"DTSTART:{to_utc(f'{day}T{at}', zone)}"
    else:
        start = f"DTSTART;VALUE=DATE:{date.fromisoformat(day):%Y%m%d}"
    # Doesn't show as busy
    return [start, f"SUMMARY:{escape('Due: ' + deadline['title'])}", "TRANSP:TRANSPARENT"]


def write_calendar(
    events: list[sqlite3.Row], deadlines: list[sqlite3.Row], zone: ZoneInfo
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//OnMyWay//OnMyWay//EN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:OnMyWay",
        # Suggested refresh time
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
    ]
    for rows, write in ((events, write_event), (deadlines, write_deadline)):
        for row in rows:
            lines += ["BEGIN:VEVENT", f"UID:{row['id']}@onmyway", f"DTSTAMP:{now}"]
            lines += write(row, zone)
            if row["notes"]:
                lines.append(f"DESCRIPTION:{escape(row['notes'])}")
            lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


def to_path(code: str | None) -> dict:
    return {"path": code and f"/api/calendar/{code}.ics"}


@router.get("/api/me/calendar-link")
def get_calendar_link(user: CurrentUser):
    with closing(connect()) as db:
        link = db.execute(
            "SELECT code FROM calendarLinks WHERE userId = ?", (user["id"],)
        ).fetchone()
    return to_path(link and link["code"])


@router.post("/api/me/calendar-link")
def make_calendar_link(link: CalendarLink, user: CurrentUser):
    if find_zone(link.zone) is None:
        raise HTTPException(status_code=400, detail="We don't know that time zone")
    with closing(connect()) as db, db:
        row = db.execute(
            """
            INSERT INTO calendarLinks (userId, code, zone) VALUES (?, ?, ?)
            ON CONFLICT (userId) DO UPDATE SET zone = excluded.zone
            RETURNING code
            """,
            (user["id"], secrets.token_hex(24), link.zone),
        ).fetchone()
    return to_path(row["code"])


@router.delete("/api/me/calendar-link", status_code=204)
def delete_calendar_link(user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("DELETE FROM calendarLinks WHERE userId = ?", (user["id"],))


# No login here, so no travel times or home address
@router.get("/api/calendar/{code}.ics")
def read_calendar_link(code: str, tasks: BackgroundTasks):
    with closing(connect()) as db:
        link = db.execute("SELECT * FROM calendarLinks WHERE code = ?", (code,)).fetchone()
        zone = link and find_zone(link["zone"])
        if zone is None:
            raise HTTPException(status_code=404, detail="This link doesn't work any more")
        # Very old dates can't be converted to UTC
        events = db.execute(
            """
            SELECT * FROM events
            WHERE userId = ? AND start >= '2000' AND start < '2100' AND NOT skipped
            ORDER BY start
            """,
            (link["userId"],),
        ).fetchall()
        deadlines = db.execute(
            "SELECT * FROM deadlines WHERE userId = ? AND NOT done ORDER BY dueDate",
            (link["userId"],),
        ).fetchall()
    tasks.add_task(check_link, link["userId"])
    return Response(
        write_calendar(events, deadlines, zone),
        media_type="text/calendar",
        headers={
            "Cache-Control": "no-cache",
            "Content-Disposition": 'inline; filename="onmyway.ics"',
            "X-Robots-Tag": "noindex",
        },
    )
