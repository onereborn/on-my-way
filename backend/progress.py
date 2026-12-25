# Whether someone has set off for an event, how far they've got and when they'll arrive.
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, NaiveDatetime

from accounts import CurrentUser
from database import connect
from routes import TravelMode
from updates import follow_update
from ways import (
    ON_THE_WAY,
    SAME_PLACE,
    ask_for_journeys,
    find_on_line,
    get_meters,
    get_my_route,
    get_spot,
)

router = APIRouter()

# Going somewhere long before it's time to leave isn't setting off, like popping to the shop.
EARLY = timedelta(minutes=30)

# For buses and trains.
CAN_CATCH = timedelta(minutes=3)  # If they leave this late, they can still catch it.
NEW_START = timedelta(minutes=10)  # How often to plan again if they're out somewhere else.


class Report(BaseModel):
    now: NaiveDatetime
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    # How many meters their location could be out by. Leave it out if this isn't where they
    # are, just where the trip starts, like home.
    accuracy: float | None = Field(default=None, ge=0)
    mode: TravelMode = "walk"
    left: bool | None = None  # For an "I've left" button. False takes it back.


# ---------- Database ----------

def create_table():
    with closing(connect()) as db, db:
        # Only the trip they're on now, so this never builds up a list of where they've been.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS trips (
                userId TEXT PRIMARY KEY,
                eventId TEXT NOT NULL,
                fromLat REAL NOT NULL,
                fromLng REAL NOT NULL,
                seenAt TEXT NOT NULL,
                leftAt TEXT,
                saidLeft INTEGER NOT NULL DEFAULT 0,
                arrivedAt TEXT
            )
            """
        )


create_table()


def load_trip(user_id: str, event_id: str) -> dict | None:
    with closing(connect()) as db:
        row = db.execute(
            "SELECT * FROM trips WHERE userId = ? AND eventId = ?", (user_id, event_id)
        ).fetchone()
    if row is None:
        return None
    trip = dict(row)
    for name in ("seenAt", "leftAt", "arrivedAt"):
        trip[name] = trip[name] and datetime.fromisoformat(trip[name])
    return trip


def save_trip(trip: dict):
    with closing(connect()) as db, db:
        db.execute(
            """
            INSERT OR REPLACE INTO trips
            VALUES (:userId, :eventId, :fromLat, :fromLng, :seenAt, :leftAt, :saidLeft, :arrivedAt)
            """,
            {
                name: value.isoformat(timespec="minutes") if isinstance(value, datetime) else value
                for name, value in trip.items()
            },
        )


# ---------- Working it out ----------

def to_minutes(time: timedelta) -> int:
    return int(time.total_seconds() // 60)


def wait_at(trip: dict, spot: tuple[float, float], now: datetime):
    trip.update(fromLat=spot[0], fromLng=spot[1], seenAt=now, leftAt=None, saidLeft=0)


# Changes the trip to match where they are, and says how many minutes are left and how many
# there were at the start.
def follow(trip: dict, report: Report, start: datetime, get_route) -> tuple[int, int]:
    here, now = (report.lat, report.lng), report.now

    if report.accuracy is None:
        # We don't know where they are, so go by the time since they said they'd left.
        if trip["leftAt"] is None:
            wait_at(trip, here, now)
        if report.left and trip["leftAt"] is None:
            trip.update(leftAt=now, saidLeft=1)
        total = get_route((trip["fromLat"], trip["fromLng"]))["minutes"]
        gone = to_minutes(now - trip["leftAt"]) if trip["leftAt"] else 0
        return min(total, max(0, total - gone)), total

    if report.left and trip["leftAt"] is None:
        trip.update(leftAt=now, saidLeft=1)
    whole = get_route((trip["fromLat"], trip["fromLng"]))
    total = whole["minutes"]
    from_start = get_meters(here, (trip["fromLat"], trip["fromLng"]))
    if from_start <= max(SAME_PLACE, report.accuracy):
        if not trip["saidLeft"]:
            trip.update(seenAt=now, leftAt=None)
        return total, total

    # A location that's out by a few meters can land on the wrong side of a big road, and
    # turning round adds a lot. So if they're next to their route, count them as on it.
    spot = here
    meters, along = find_on_line(here, whole["line"])
    if meters <= ON_THE_WAY:
        spot = get_spot(whole["line"], along)
    left = get_route(spot)["minutes"]
    if trip["saidLeft"]:
        return left, max(left, total)

    is_time = now >= start - timedelta(minutes=total) - EARLY
    if is_time and left < total:
        if trip["leftAt"] is None:
            # They left at some point since we last saw them there.
            trip["leftAt"] = min(now, max(trip["seenAt"], now - timedelta(minutes=total - left)))
    else:
        # They've gone somewhere else, so the trip starts from there now.
        wait_at(trip, here, now)
        total = left
    return left, total


# How many minutes are left after this point on the line, going by the timetable. None if they're
# still walking to the first stop, as they might miss it.
def get_minutes_after(journey: dict, along: float) -> int | None:
    first = 0
    for number, step in enumerate(journey["steps"]):
        last = first + len(step["line"]) - 1
        if along <= last:
            if number == 0 and len(journey["steps"]) > 1:
                return None
            leave = datetime.fromisoformat(step["leaveAt"])
            arrive = datetime.fromisoformat(step["arriveAt"])
            part = max(0, along - first) / max(1, last - first)
            there = datetime.fromisoformat(journey["arriveAt"])
            return to_minutes(there - leave - (arrive - leave) * part)
        first = last + 1
    return 0


# Like follow, but for buses and trains. They leave at set times, so setting off a minute late can
# mean a long wait for the next one. Also says when they have to leave.
def follow_journey(
    trip: dict, report: Report, start: datetime, place: tuple[float, float], find
) -> tuple[int, int, datetime]:
    here, now = (report.lat, report.lng), report.now
    knows_where = report.accuracy is not None

    def get_plan() -> tuple[dict, datetime]:
        plan = find((trip["fromLat"], trip["fromLng"]), start)
        return plan, datetime.fromisoformat(plan["leaveAt"])

    if not knows_where and trip["leftAt"] is None:
        wait_at(trip, here, now)
    plan, leave_at = get_plan()
    if report.left and trip["leftAt"] is None:
        trip.update(leftAt=now, saidLeft=1)

    beside, along = find_on_line(here, plan["line"])
    if knows_where and not trip["saidLeft"]:
        home = (trip["fromLat"], trip["fromLng"])
        if get_meters(here, home) <= max(SAME_PLACE, report.accuracy):
            trip.update(seenAt=now, leftAt=None)
        elif trip["leftAt"] is None:
            is_closer = get_meters(here, place) < get_meters(home, place)
            if now >= leave_at - EARLY and (beside <= ON_THE_WAY or is_closer):
                # They left at some point since we last saw them there.
                trip["leftAt"] = min(now, max(trip["seenAt"], leave_at))
            elif now - trip["seenAt"] >= NEW_START:
                # They've gone somewhere else, so the trip starts from there now.
                wait_at(trip, here, now)
                plan, leave_at = get_plan()

    # Where they are says the most, once they're on the way.
    minutes = None
    if trip["leftAt"] and knows_where and beside <= ON_THE_WAY:
        minutes = get_minutes_after(plan, along)
    if minutes is not None:
        there = now + timedelta(minutes=minutes)
    else:
        leaving = trip["leftAt"] or now
        if leaving > leave_at + CAN_CATCH:
            plan = find((trip["fromLat"], trip["fromLng"]), leaving, False)
        there = datetime.fromisoformat(plan["arriveAt"])

    # We'd know if they were there, so there's always at least a minute left.
    left = max(1 if knows_where else 0, to_minutes(there - now))
    if trip["leftAt"]:
        return left, max(left, to_minutes(there - trip["leftAt"])), leave_at
    left = min(left, max(1, to_minutes(there - leave_at)))  # They haven't set off yet.
    return left, left, leave_at


# ---------- Addresses the website can call ----------

# Send this every minute for the next event. The status is one of:
#   "waiting"   not time to leave yet
#   "leaveNow"  it's past the time to leave, and they haven't
#   "onTheWay"  they've left
#   "arrived"   they're there
@router.post("/api/events/{event_id}/progress")
def report_progress(event_id: str, report: Report, user: CurrentUser):
    with closing(connect()) as db:
        event = db.execute(
            "SELECT * FROM events WHERE id = ? AND userId = ?", (event_id, user["id"])
        ).fetchone()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    if event["lat"] is None:
        raise HTTPException(status_code=400, detail="This event has no spot on the map")

    report.now = now = report.now.replace(second=0, microsecond=0)
    here, place = (report.lat, report.lng), (event["lat"], event["lng"])
    start = datetime.fromisoformat(event["start"])
    if report.accuracy is not None and report.accuracy > 1000:
        report.accuracy = None  # Some computers only know which town they're in.

    trip = load_trip(user["id"], event_id)
    if trip is None:
        trip = {"userId": user["id"], "eventId": event_id, "arrivedAt": None}
        wait_at(trip, here, now)
    # The event might have been moved to later, or they might have pressed the button by mistake.
    if report.left is False or (trip["arrivedAt"] and trip["arrivedAt"] < start - EARLY):
        trip["arrivedAt"] = None
        wait_at(trip, here, now)

    if trip["arrivedAt"] is None and report.accuracy is not None:
        # Being inside a building can put a location out by a street or two.
        close_enough = min(300, max(SAME_PLACE, report.accuracy))
        if get_meters(here, place) <= close_enough:
            trip["arrivedAt"] = now

    left = total = 0
    leave_by = start
    if trip["arrivedAt"] is None and report.mode == "transit":
        left, total, leave_by = follow_journey(
            trip,
            report,
            start,
            place,
            lambda spot, *when: ask_for_journeys(user, spot, place, *when)[0],
        )
    elif trip["arrivedAt"] is None:
        left, total = follow(
            trip,
            report,
            start,
            lambda spot: get_my_route(user, spot, place, report.mode, start),
        )
        leave_by = start - timedelta(minutes=total)
    save_trip(trip)

    arrive_at = now + timedelta(minutes=left)
    if trip["arrivedAt"]:
        status, leave_by, arrive_at = "arrived", None, trip["arrivedAt"]
    elif trip["leftAt"] and left == 0:
        status = "arrived"
        arrive_at = trip["leftAt"] + timedelta(minutes=total)
    elif trip["leftAt"]:
        status = "onTheWay"
    elif now < leave_by:
        status, arrive_at = "waiting", start  # If they leave on time.
    else:
        status = "leaveNow"

    late = max(0, to_minutes(arrive_at - start))
    follow_update(event, user["id"], status, late)  # Only if they're telling everyone.

    progress = 0
    if status == "arrived":
        progress = 1
    elif trip["leftAt"] and total:
        progress = round(1 - left / total, 2)

    def to_text(time: datetime | None) -> str | None:
        return time and time.isoformat(timespec="minutes")

    return {
        "status": status,
        "leaveBy": to_text(leave_by),
        "leftAt": to_text(trip["leftAt"]),
        "arriveAt": to_text(arrive_at),
        "minutesLeft": left,
        "minutesLate": late,
        "progress": progress,
    }
