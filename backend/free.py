from contextlib import closing
from datetime import datetime, time, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, NaiveDatetime, field_validator, model_validator

from accounts import CurrentUser
from database import connect
from friends import find_person, get_status

router = APIRouter()

Slot = tuple[datetime, datetime]

# How long to keep free for an event that has no end time.
USUAL_LENGTH = timedelta(hours=1)


class FindFree(BaseModel):
    usernames: list[str] = Field(min_length=1, max_length=20)
    start: NaiveDatetime  # Look between these two times.
    end: NaiveDatetime
    minutes: int = Field(default=60, ge=5, le=1440)  # How long you need.
    dayStart: time = time(9)  # Don't suggest anything earlier or later in the day.
    dayEnd: time = time(21)

    @field_validator("dayStart", "dayEnd")
    @classmethod
    def check_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Send times like 09:00")
        return value

    @model_validator(mode="after")
    def check_times(self):
        if not 2000 <= self.start.year < 2100:
            raise ValueError("Check the year")
        if self.end <= self.start:
            raise ValueError("The end has to be after the start")
        if self.end - self.start > timedelta(days=31):
            raise ValueError("You can only look at up to 31 days")
        if self.dayEnd <= self.dayStart:
            raise ValueError("The end of the day has to be after the start of the day")
        return self


# ---------- Calculations ----------

def find_gaps(busy: list[Slot], start: datetime, end: datetime, length: timedelta) -> list[Slot]:
    gaps = []
    free_from = start
    for busy_start, busy_end in sorted(busy):
        if min(busy_start, end) - free_from >= length:
            gaps.append((free_from, min(busy_start, end)))
        free_from = max(free_from, busy_end)
    if end - free_from >= length:
        gaps.append((free_from, end))
    return gaps


def find_free(busy: list[Slot], search: FindFree) -> list[Slot]:
    free = []
    day = search.start.date()
    while day <= search.end.date():
        free += find_gaps(
            busy,
            max(search.start, datetime.combine(day, search.dayStart)),
            min(search.end, datetime.combine(day, search.dayEnd)),
            timedelta(minutes=search.minutes),
        )
        day += timedelta(days=1)
    return free


# ---------- Addresses the website can call ----------

# When you and these friends are all free. It never says who is busy, or with what.
@router.post("/api/free")
def get_free(search: FindFree, user: CurrentUser):
    with closing(connect()) as db:
        ids = {user["id"]}
        for username in search.usernames:
            person = find_person(db, username, user["id"])
            if get_status(db, user["id"], person["id"]) not in ("friends", "you"):
                raise HTTPException(status_code=400, detail=f"{username} isn't your friend")
            ids.add(person["id"])
        marks = ", ".join("?" * len(ids))
        rows = db.execute(
            f"""
            SELECT start, "end" FROM events
            WHERE userId IN ({marks}) AND start < ? AND NOT skipped
            """,
            (*ids, search.end.isoformat(timespec="minutes")),
        ).fetchall()

    busy = []
    for row in rows:
        start = datetime.fromisoformat(row["start"])
        end = datetime.fromisoformat(row["end"]) if row["end"] else start + USUAL_LENGTH
        busy.append((start, end))
    return {
        "free": [
            {
                "start": start.isoformat(timespec="minutes"),
                "end": end.isoformat(timespec="minutes"),
            }
            for start, end in find_free(busy, search)
        ]
    }
