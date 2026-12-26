from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from accounts import CurrentUser
from calendar_file import CalendarFileError, read_calendar
from database import connect
from invites import tidy_invites
from timetable_link import forget_link

router = APIRouter()


class Timetable(BaseModel):
    file: str = Field(max_length=2_000_000)  # Contents of the .ics file
    zone: str = Field(max_length=100)  # e.g. Europe/London
    # Used for places like "Room 12"
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_spot(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        return self


# Adds up to a year ahead, skipping duplicates
@router.post("/api/timetable", status_code=201)
def add_timetable(timetable: Timetable, user: CurrentUser):
    today = date.today()
    try:
        # Could still be yesterday in their time zone
        result = read_calendar(
            timetable.file,
            timetable.zone,
            today - timedelta(days=1),
            today + timedelta(days=366),
        )
    except CalendarFileError as error:
        raise HTTPException(status_code=400, detail=str(error))

    with closing(connect()) as db, db:
        rows = db.execute(
            "SELECT title, start, fileId FROM events WHERE userId = ?", (user["id"],)
        ).fetchall()
        known = {(row["title"], row["start"]) for row in rows} | {row["fileId"] for row in rows}

        # Group weekly classes into a series
        classes = defaultdict(list)
        for event in result.events:
            event["start_text"] = event["start"].isoformat(timespec="minutes")
            if event["fileId"] in known or (event["title"], event["start_text"]) in known:
                continue
            classes[event["title"], event["start"].weekday(), event["start"].time()].append(event)

        added = 0
        for weeks in classes.values():
            series_id = str(uuid4()) if len(weeks) > 1 else None
            for event in weeks:
                lat, lng = event["spot"] or (timetable.lat, timetable.lng)
                end = event["end"] and event["end"].isoformat(timespec="minutes")
                # The same file could be uploaded twice at once
                added += db.execute(
                    """
                    INSERT OR IGNORE INTO events
                        (id, title, place, start, "end", travelMinutes, readyMinutes,
                        lat, lng, seriesId, userId, type, fileId)
                    VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, 'class', ?)
                    """,
                    (
                        str(uuid4()),
                        event["title"],
                        event["place"],
                        event["start_text"],
                        end,
                        lat,
                        lng,
                        series_id,
                        user["id"],
                        event["fileId"],
                    ),
                ).rowcount
    return {
        "added": added,
        "alreadyThere": len(result.events) - added,
        "finished": result.finished,
        "leftOut": result.left_out,
        "check": result.check,
    }


# Only events from a file or link
@router.delete("/api/timetable", status_code=204)
def delete_timetable(user: CurrentUser):
    with closing(connect()) as db, db:
        deleted = db.execute(
            "DELETE FROM events WHERE userId = ? AND fileId IS NOT NULL", (user["id"],)
        ).rowcount
        tidy_invites(db)
        had_link = forget_link(db, user["id"])
    if deleted == 0 and not had_link:
        raise HTTPException(status_code=404, detail="There's no timetable to delete")
