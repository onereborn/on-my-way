# Weeks of repeating events that are off, like half term. They stay saved, so they can come back.
from contextlib import closing
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, model_validator

from accounts import CurrentUser
from database import connect

router = APIRouter()


class SkipWeeks(BaseModel):
    firstDay: date
    lastDay: date
    seriesId: str | None = None  # Leave it out for every weekly class.
    skip: bool = True  # False brings them back.

    @model_validator(mode="after")
    def check_days(self):
        if self.lastDay < self.firstDay:
            raise ValueError("The last day can't be before the first")
        return self


# The weeks you've skipped. None of the other addresses include them.
@router.get("/api/skips")
def list_skips(user: CurrentUser):
    with closing(connect()) as db:
        rows = db.execute(
            """
            SELECT id, seriesId, title, place, start, "end", type FROM events
            WHERE userId = ? AND skipped AND seriesId IS NOT NULL ORDER BY start
            """,
            (user["id"],),
        ).fetchall()
    return [
        {name: value for name, value in dict(row).items() if value is not None} for row in rows
    ]


# Skips every week that starts on these days, or brings it back. Says how many that was.
@router.put("/api/skips")
def skip_weeks(weeks: SkipWeeks, user: CurrentUser):
    values = {
        "me": user["id"],
        "series": weeks.seriesId,
        "first": weeks.firstDay.isoformat(),
        "last": weeks.lastDay.isoformat(),
        "skip": weeks.skip,
    }
    which = "seriesId = :series"
    if weeks.seriesId is None:
        which = "seriesId IS NOT NULL AND type = 'class'"

    with closing(connect()) as db, db:
        if weeks.seriesId is not None and not db.execute(
            "SELECT 1 FROM events WHERE userId = :me AND seriesId = :series", values
        ).fetchone():
            raise HTTPException(status_code=404, detail="Repeating event not found")
        changed = db.execute(
            f"""
            UPDATE events SET skipped = :skip
            WHERE userId = :me AND {which} AND skipped != :skip
                AND substr(start, 1, 10) BETWEEN :first AND :last
            """,
            values,
        ).rowcount
        # Everyone who said yes to an invite has a copy, so skip those too.
        db.execute(
            """
            UPDATE events SET skipped = (
                SELECT skipped FROM events AS original WHERE original.id = events.hostEventId
            )
            WHERE hostEventId IN (
                SELECT id FROM events WHERE userId = :me AND seriesId IS NOT NULL
            )
            """,
            values,
        )
    return {"changed": changed}
