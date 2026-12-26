# Keeps a timetable the same as the calendar link it came from
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from time import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from accounts import CurrentUser
from calendar_file import CalendarFileError, Result, find_zone, read_calendar
from database import connect
from invites import change_event, tidy_invites
from web_file import LinkError, clean_link, download

router = APIRouter()

CHECK_EVERY = 3 * 60 * 60  # Seconds
SHORTEST_WAIT = 60
SAME_CLASS = timedelta(days=6)  # A class moved further than this counts as a new one

DETAILS = ("title", "place", "start", "end", "lat", "lng")


class TimetableLink(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    zone: str = Field(max_length=100)  # e.g. Europe/London
    # Used for places like "Room 12"
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_spot(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        return self


def create_tables():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS timetableLinks (
                userId TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                zone TEXT NOT NULL,
                lat REAL,
                lng REAL,
                checkedAt INTEGER NOT NULL,
                problem TEXT
            )
            """
        )
        # What the link said last time, to spot what changed
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS linkedClasses (
                userId TEXT NOT NULL,
                fileId TEXT NOT NULL,
                uid TEXT NOT NULL,
                title TEXT NOT NULL,
                place TEXT NOT NULL,
                start TEXT NOT NULL,
                "end" TEXT,
                lat REAL,
                lng REAL,
                PRIMARY KEY (userId, fileId)
            )
            """
        )


create_tables()


def get_link(db: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM timetableLinks WHERE userId = ?", (user_id,)).fetchone()


def to_link(link: sqlite3.Row | None) -> dict:
    if link is None:
        return {"url": None, "zone": None, "checkedMinutesAgo": None, "problem": None}
    return {
        "url": link["url"],
        "zone": link["zone"],
        "checkedMinutesAgo": max(0, int(time()) - link["checkedAt"]) // 60,
        "problem": link["problem"],
    }


def forget_link(db: sqlite3.Connection, user_id: str) -> bool:
    db.execute("DELETE FROM linkedClasses WHERE userId = ?", (user_id,))
    return db.execute("DELETE FROM timetableLinks WHERE userId = ?", (user_id,)).rowcount == 1


def read_link(url: str, zone: str) -> tuple[Result, date]:
    # Could still be yesterday in their time zone
    first_day = date.today() - timedelta(days=1)
    text = download(url)
    if "BEGIN:VCALENDAR" not in text.upper():
        raise LinkError("That link isn't a calendar. It might need a login")
    try:
        return read_calendar(text, zone, first_day, first_day + timedelta(days=367)), first_day
    except CalendarFileError as error:
        raise LinkError(str(error))


# Pairs classes that moved or got a new id with what they were before
def match_classes(old: dict[str, dict], new: dict[str, dict]) -> dict[str, str]:
    pairs = {file_id: file_id for file_id in new if file_id in old}
    lost = {file_id: old[file_id] for file_id in old if file_id not in new}

    same_time = {(event["title"], event["start"]): file_id for file_id, event in lost.items()}
    for file_id, event in new.items():
        if file_id not in pairs:
            before = same_time.pop((event["title"], event["start"]), None)
            if before is not None:
                pairs[file_id] = before
                del lost[before]

    same_uid = {}
    for file_id, event in lost.items():
        same_uid.setdefault(event["uid"], []).append((event["start"], file_id))
    for file_id, event in new.items():
        others = same_uid.get(event["uid"])
        if file_id in pairs or not others:
            continue
        start = datetime.fromisoformat(event["start"])

        # The same week first, then the nearest
        def get_distance(other: tuple[str, str]) -> tuple[bool, timedelta]:
            at = datetime.fromisoformat(other[0])
            return at.isocalendar()[:2] != start.isocalendar()[:2], abs(at - start)

        nearest = min(others, key=get_distance)
        if get_distance(nearest)[1] <= SAME_CLASS:
            pairs[file_id] = nearest[1]
            others.remove(nearest)
    return pairs


def add_classes(db: sqlite3.Connection, user_id: str, events: list[dict]) -> int:
    rows = db.execute(
        "SELECT id, title, start, fileId, seriesId FROM events WHERE userId = ?", (user_id,)
    ).fetchall()
    ids = {row["fileId"] for row in rows}
    same_time = {(row["title"], row["start"]): row for row in rows}

    def get_slot(event) -> tuple:
        start = datetime.fromisoformat(event["start"])
        return event["title"], start.weekday(), start.time()

    # Weekly classes share a series
    slots = {}
    for row in rows:
        if row["fileId"] is not None:
            slots.setdefault(get_slot(row), []).append((row["id"], row["seriesId"]))

    added = 0
    for event in events:
        if event["fileId"] in ids:
            continue
        there = same_time.get((event["title"], event["start"]))
        if there is not None:
            # Already added from a file
            if there["fileId"] is not None:
                db.execute(
                    "UPDATE events SET fileId = ? WHERE id = ?", (event["fileId"], there["id"])
                )
            continue
        weeks = slots.setdefault(get_slot(event), [])
        event_id = str(uuid4())
        db.execute(
            """
            INSERT INTO events
                (id, title, place, start, "end", travelMinutes, readyMinutes,
                lat, lng, userId, type, fileId)
            VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?, 'class', ?)
            """,
            (event_id, *(event[name] for name in DETAILS), user_id, event["fileId"]),
        )
        weeks.append((event_id, None))
        added += 1

    for weeks in slots.values():
        alone = [event_id for event_id, series_id in weeks if series_id is None]
        if alone and len(weeks) > 1:
            series_id = next((series for _, series in weeks if series), None) or str(uuid4())
            db.executemany(
                "UPDATE events SET seriesId = ? WHERE id = ?",
                [(series_id, event_id) for event_id in alone],
            )
    return added


# Only touches what the link changed, so the user's own edits stay
def update_classes(
    db: sqlite3.Connection, link: sqlite3.Row, result: Result, first_day: date
) -> dict:
    user_id = link["userId"]
    old = {
        row["fileId"]: dict(row)
        for row in db.execute("SELECT * FROM linkedClasses WHERE userId = ?", (user_id,))
        if row["start"] >= first_day.isoformat()
    }
    if old and not result.events:
        raise LinkError("The link is empty now, so we kept your classes")

    new = {}
    for event in result.events:
        lat, lng = event["spot"] or (link["lat"], link["lng"])
        new[event["fileId"]] = {
            "fileId": event["fileId"],
            "uid": event["uid"],
            "title": event["title"],
            "place": event["place"],
            "start": event["start"].isoformat(timespec="minutes"),
            "end": event["end"] and event["end"].isoformat(timespec="minutes"),
            "lat": lat,
            "lng": lng,
        }

    pairs = match_classes(old, new)
    changed = 0
    for file_id, before in pairs.items():
        changes = {
            name: new[file_id][name]
            for name in DETAILS
            if new[file_id][name] != old[before][name]
        }
        if file_id == before and not changes:
            continue
        mine = db.execute(
            "SELECT * FROM events WHERE userId = ? AND fileId = ?", (user_id, before)
        ).fetchone()
        if mine is None:
            continue  # They deleted it
        # A spot they picked themselves stays
        if (mine["lat"], mine["lng"]) != (old[before]["lat"], old[before]["lng"]):
            changes.pop("lat", None)
            changes.pop("lng", None)
        if "start" in changes or "end" in changes:
            after = {**dict(mine), **changes}
            if after["end"] is not None and after["end"] <= after["start"]:
                changes |= {name: new[file_id][name] for name in ("start", "end")}
        change_event(db, mine["id"], {**changes, "fileId": file_id})
        changed += bool(changes)

    # Some links leave out classes once they've started
    now = datetime.now(find_zone(link["zone"])).isoformat(timespec="minutes")[:16]
    removed = 0
    for file_id in old.keys() - set(pairs.values()):
        if old[file_id]["start"] <= now:
            continue
        removed += db.execute(
            "DELETE FROM events WHERE userId = ? AND fileId = ?", (user_id, file_id)
        ).rowcount
    if removed:
        tidy_invites(db)
    added = add_classes(db, user_id, [new[id] for id in new if id not in pairs])

    db.execute("DELETE FROM linkedClasses WHERE userId = ?", (user_id,))
    db.executemany(
        """
        INSERT INTO linkedClasses (userId, fileId, uid, title, place, start, "end", lat, lng)
        VALUES (:userId, :fileId, :uid, :title, :place, :start, :end, :lat, :lng)
        """,
        [{**event, "userId": user_id} for event in new.values()],
    )
    return {
        "added": added,
        "changed": changed,
        "removed": removed,
        "leftOut": result.left_out,
        "check": result.check,
    }


# None if someone else is checking it, or it was checked not long ago
def start_check(user_id: str, wait: int) -> sqlite3.Row | None:
    now = int(time())
    with closing(connect()) as db:
        link = get_link(db, user_id)
        if link is None or link["checkedAt"] > now - wait:
            return None
        with db:
            claimed = db.execute(
                "UPDATE timetableLinks SET checkedAt = ? WHERE userId = ? AND checkedAt = ?",
                (now, user_id, link["checkedAt"]),
            ).rowcount
    return link if claimed else None


def check_link(user_id: str, wait: int = CHECK_EVERY) -> dict | None:
    link = start_check(user_id, wait)
    if link is None:
        return None
    changes = problem = None
    try:
        result, first_day = read_link(link["url"], link["zone"])
    except LinkError as error:
        problem = str(error)
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # avoids races
        now = get_link(db, user_id)
        if now is None or now["url"] != link["url"]:
            return None  # They changed it meanwhile
        if problem is None:
            try:
                changes = update_classes(db, now, result, first_day)
            except LinkError as error:
                problem = str(error)
        db.execute(
            "UPDATE timetableLinks SET problem = ? WHERE userId = ?", (problem, user_id)
        )
    return changes


NOTHING = {"added": 0, "changed": 0, "removed": 0, "leftOut": 0, "check": []}


@router.get("/api/timetable/link")
def get_timetable_link(user: CurrentUser):
    with closing(connect()) as db:
        return to_link(get_link(db, user["id"]))


@router.put("/api/timetable/link")
def set_timetable_link(link: TimetableLink, user: CurrentUser):
    if find_zone(link.zone) is None:
        raise HTTPException(status_code=400, detail="We don't know that time zone")
    try:
        url = clean_link(link.url)
        result, first_day = read_link(url, link.zone)
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")  # avoids races
            db.execute(
                """
                INSERT OR REPLACE INTO timetableLinks (userId, url, zone, lat, lng, checkedAt)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user["id"], url, link.zone, link.lat, link.lng, int(time())),
            )
            saved = get_link(db, user["id"])
            return {**to_link(saved), **update_classes(db, saved, result, first_day)}
    except LinkError as error:
        raise HTTPException(status_code=400, detail=str(error))


# Checks now, instead of waiting
@router.post("/api/timetable/link/check")
def check_timetable_link(user: CurrentUser):
    changes = check_link(user["id"], SHORTEST_WAIT)
    with closing(connect()) as db:
        link = get_link(db, user["id"])
    if link is None:
        raise HTTPException(status_code=404, detail="You haven't added a timetable link")
    return {**to_link(link), **(changes or NOTHING)}


# The classes stay
@router.delete("/api/timetable/link", status_code=204)
def delete_timetable_link(user: CurrentUser):
    with closing(connect()) as db, db:
        if not forget_link(db, user["id"]):
            raise HTTPException(status_code=404, detail="You haven't added a timetable link")
