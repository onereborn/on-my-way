# How often someone gets to things on time. Private, with no locations saved
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Query

from accounts import CurrentUser
from database import connect

router = APIRouter()

KEEP_FOR = timedelta(days=366)
LONGEST_GAP = timedelta(minutes=10)
TOO_EARLY = timedelta(hours=3)  # Probably there for something else
MOST_TRIPS = 10


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS onTime (
                userId TEXT NOT NULL,
                eventId TEXT NOT NULL,
                title TEXT NOT NULL,
                place TEXT NOT NULL,
                start TEXT NOT NULL,
                mode TEXT NOT NULL,
                minutesLate INTEGER NOT NULL,
                leftLate INTEGER,
                PRIMARY KEY (userId, eventId)
            )
            """
        )


create_table()


def to_minutes(time: timedelta) -> int:
    return max(0, int(time.total_seconds() // 60))


# Phones stop reporting while the screen is off, so they may have got there a while ago.
# None if there's no way to tell
def guess_arrival(before: dict, now: datetime, start: datetime) -> datetime | None:
    if now <= start:
        return now if start - now <= TOO_EARLY else None
    if before["reportedAt"] is None:
        return None
    if now - before["reportedAt"] <= LONGEST_GAP:
        return now
    return None if before["status"] == "waiting" else min(now, before["arriveAt"])


# before is their last report, for this trip
def save_result(
    event: sqlite3.Row,
    mode: str,
    before: dict,
    status: str,
    now: datetime,
    arrive_at: datetime | None,
    left_late: int | None,
):
    ids = (event["userId"], event["id"])
    start = datetime.fromisoformat(event["start"])
    if status == "arrived" and before["status"] == "arrived" and now > start:
        return  # Already saved
    if status == "arrived" and before["status"] == "leaveNow":
        left_late = to_minutes(before["arriveAt"] - start)

    with closing(connect()) as db, db:
        if status not in ("onTheWay", "arrived") or arrive_at is None:
            db.execute("DELETE FROM onTime WHERE userId = ? AND eventId = ?", ids)
            return
        db.execute(
            """
            INSERT INTO onTime (userId, eventId, title, place, start, mode, minutesLate, leftLate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (userId, eventId) DO UPDATE SET
                title = excluded.title, place = excluded.place, start = excluded.start,
                mode = excluded.mode, minutesLate = excluded.minutesLate,
                leftLate = COALESCE(excluded.leftLate, leftLate)
            """,
            (
                *ids,
                event["title"],
                event["place"],
                event["start"],
                mode,
                to_minutes(arrive_at - start),
                left_late,
            ),
        )
        db.execute(
            "DELETE FROM onTime WHERE userId = ? AND start < ?",
            (event["userId"], (date.today() - KEEP_FOR).isoformat()),
        )


def get_average(minutes: list[int]) -> int | None:
    return round(sum(minutes) / len(minutes)) if minutes else None


@router.get("/api/on-time")
def get_on_time(user: CurrentUser, days: int = Query(default=90, ge=7, le=366)):
    with closing(connect()) as db:
        rows = db.execute(
            "SELECT * FROM onTime WHERE userId = ? AND start >= ? ORDER BY start",
            (user["id"], (date.today() - timedelta(days=days)).isoformat()),
        ).fetchall()

    # The same class at the same time each week is one trip
    groups = defaultdict(list)
    for row in rows:
        start = datetime.fromisoformat(row["start"])
        groups[row["title"], start.strftime("%A"), start.strftime("%H:%M")].append(row)

    late_trips = []
    for (title, day, time), trips in groups.items():
        late = [row for row in trips if row["minutesLate"]]
        if late:
            late_trips.append(
                {
                    "title": title,
                    "place": trips[-1]["place"],
                    "day": day,
                    "time": time,
                    "trips": len(trips),
                    "late": len(late),
                    "averageLate": get_average([row["minutesLate"] for row in late]),
                    "leftLate": sum(bool(row["leftLate"]) for row in late),
                }
            )
    late_trips.sort(key=lambda trip: (-trip["late"], -trip["averageLate"], trip["title"]))

    modes = Counter(row["mode"] for row in rows)
    on_time = Counter(row["mode"] for row in rows if not row["minutesLate"])
    return {
        "trips": len(rows),
        "onTime": on_time.total(),
        "percent": round(100 * on_time.total() / len(rows)) if rows else None,
        "averageLate": get_average([row["minutesLate"] for row in rows if row["minutesLate"]]),
        "lateTrips": late_trips[:MOST_TRIPS],
        "modes": [
            {"mode": mode, "trips": trips, "onTime": on_time[mode]}
            for mode, trips in modes.most_common()
        ],
    }


@router.delete("/api/on-time", status_code=204)
def forget_on_time(user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("DELETE FROM onTime WHERE userId = ?", (user["id"],))
