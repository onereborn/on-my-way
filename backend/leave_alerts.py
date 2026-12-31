# Works out when people have to leave, and tells the phones that asked to know
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import HTTPException

from accounts import to_user
from alerts import deliver, get_now, shorten, write_time
from database import connect
from ways import Spot, get_my_route

LONGEST_CHECK = 15  # Seconds, so slow directions can't hold up other people's alerts

LOOK_AHEAD = timedelta(hours=12)
LATE = timedelta(minutes=10)
ONE_TRIP = timedelta(hours=3)  # With longer between events, they've probably been home
SEEN_LATELY = timedelta(hours=1)
CHECK_AGAIN = timedelta(minutes=10)  # Min time between checks of the same trip
TRY_AGAIN = timedelta(minutes=5)  # After directions didn't work
KEEP_TRYING = 10 * 60  # Seconds, if their phone is off when it's time to leave


@dataclass
class Trip:
    key: tuple[str, str, str]  # user, time zone, event
    user: dict
    event: sqlite3.Row
    start: datetime
    leave_from: Spot | None
    now: datetime
    devices: list[sqlite3.Row]

    # The plan is out of date if any of these change
    def get_details(self) -> tuple:
        spot = self.leave_from and tuple(round(number, 3) for number in self.leave_from)
        names = ("start", "lat", "lng", "travelMinutes")
        return (*(self.event[name] for name in names), self.get_mode(), spot)

    def get_mode(self) -> str:
        return self.event["travel"] or self.get_setting("travel")

    def get_setting(self, name: str):
        usual = {"travel": "walk", "alertMinutes": 10, "clock": "12"}
        return (self.user["settings"] or {}).get(name, usual[name])


@dataclass
class Plan:
    details: tuple
    minutes: int | None  # None if there's no way to know
    checked_at: datetime
    worked: bool


plans: dict[tuple, Plan] = {}


def get_end(event: sqlite3.Row) -> datetime:
    return datetime.fromisoformat(event["end"] or event["start"])


# The event they'd come straight from. Events have to be in time order
def find_event_before(events: list[sqlite3.Row], event: sqlite3.Row) -> sqlite3.Row | None:
    earlier = events[: events.index(event)]
    if not earlier:
        return None
    before = max(earlier, key=get_end)
    if datetime.fromisoformat(event["start"]) - get_end(before) >= ONE_TRIP:
        return None
    return before


# Where the app saw them last, or the event before, or home
def find_start(
    before: sqlite3.Row | None, seen: sqlite3.Row | None, home: dict | None, now: datetime
) -> Spot | None:
    if seen is not None:
        seen_at = datetime.fromisoformat(seen["seenAt"])
        is_newest = before is None or seen_at >= datetime.fromisoformat(before["start"])
        if is_newest and abs(now - seen_at) <= SEEN_LATELY:
            return seen["fromLat"], seen["fromLng"]
    if before is not None and before["lat"] is not None:
        return before["lat"], before["lng"]
    return (home["lat"], home["lng"]) if home else None


# From their last report, or what they told friends
def has_left(
    db: sqlite3.Connection, event: sqlite3.Row, seen: sqlite3.Row | None, now: datetime
) -> bool:
    if seen is not None and seen["status"] in ("onTheWay", "arrived"):
        if abs(now - datetime.fromisoformat(seen["reportedAt"])) <= ONE_TRIP:
            return True
    return db.execute(
        """
        SELECT 1 FROM updates WHERE eventId = ? AND userId = ? AND eventStart = ?
            AND status IN ('onTheWay', 'arrived')
        """,
        (event["hostEventId"] or event["id"], event["userId"], event["start"]),
    ).fetchone() is not None


def list_trips() -> list[Trip]:
    trips = []
    with closing(connect()) as db:
        groups = defaultdict(list)
        for device in db.execute(
            """
            SELECT notificationDevices.* FROM notificationDevices
            JOIN sessions USING (tokenHash, userId) WHERE expires > ?
            """,
            (int(time.time()),),
        ):
            groups[device["userId"], device["zone"]].append(device)

        for (user_id, zone), devices in groups.items():
            now = get_now(zone)
            row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            user = to_user(row)
            current = db.execute("SELECT * FROM trips WHERE userId = ?", (user_id,)).fetchone()
            events = db.execute(
                """
                SELECT * FROM events WHERE userId = ? AND NOT skipped AND start BETWEEN ? AND ?
                ORDER BY start
                """,
                (
                    user_id,
                    (now - timedelta(days=1)).isoformat(timespec="minutes"),
                    (now + LOOK_AHEAD).isoformat(timespec="minutes"),
                ),
            ).fetchall()
            for event in events:
                start = datetime.fromisoformat(event["start"])
                seen = current if current and current["eventId"] == event["id"] else None
                if start < now or has_left(db, event, seen, now):
                    continue
                spot = find_start(find_event_before(events, event), seen, user["home"], now)
                key = (user_id, zone, event["id"])
                trips.append(Trip(key, user, event, start, spot, now, devices))
    return trips


def get_leave_time(trip: Trip, plan: Plan) -> datetime:
    return trip.start - timedelta(minutes=plan.minutes or 0)


def make_plan(trip: Trip, old: Plan | None) -> Plan:
    event, details = trip.event, trip.get_details()
    minutes, worked = event["travelMinutes"], True
    if trip.leave_from and event["lat"] is not None:
        place = (event["lat"], event["lng"])
        try:
            route = get_my_route(trip.user, trip.leave_from, place, trip.get_mode(), trip.start)
            minutes = route["minutes"]
        except HTTPException:
            worked = False
            if old is not None and old.details == details:
                minutes = old.minutes
    return Plan(details, minutes or None, trip.now, worked)


# More often as it gets closer, as buses can be late
def needs_check(trip: Trip, plan: Plan | None) -> bool:
    if plan is None or plan.details != trip.get_details():
        return True
    leave_at = get_leave_time(trip, plan)
    if trip.now >= leave_at:
        return False
    age = trip.now - plan.checked_at
    if not plan.worked:
        return age >= TRY_AGAIN
    early = leave_at - timedelta(minutes=trip.get_setting("alertMinutes"))
    left = (early if trip.now < early else leave_at) - trip.now
    return age >= max(CHECK_AGAIN, left * 3)


def get_kind(trip: Trip, plan: Plan) -> str | None:
    leave_at = get_leave_time(trip, plan)
    if trip.now >= leave_at:
        return "leaveNow"
    if trip.now >= leave_at - timedelta(minutes=trip.get_setting("alertMinutes")):
        return "early"
    return None


def write_length(minutes: int) -> str:
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def make_message(trip: Trip, plan: Plan, kind: str) -> dict:
    title, place = shorten(trip.event["title"]), shorten(trip.event["place"])
    clock, leave_at = trip.get_setting("clock"), get_leave_time(trip, plan)
    starts = write_time(trip.start, clock)
    when = "now"
    if kind == "early":
        when = f"in {write_length(int((leave_at - trip.now).total_seconds() // 60))}"

    if plan.minutes is None:
        words = (f"{title} starts {when}", f"It starts at {starts} at {place}.")
    else:
        leave = write_time(leave_at, clock)
        words = (f"Leave {when} for {title}", f"Leave by {leave} to be at {place} for {starts}.")
        if trip.now >= leave_at + LATE:  # e.g. it was only just added
            length = write_length(plan.minutes)
            words = (words[0], f"It takes {length} to get to {place}, and it starts at {starts}.")
    event_id = trip.event["id"]
    return {
        "title": words[0],
        "body": words[1],
        "tag": f"leave {event_id}",
        "kind": kind,
        "eventId": event_id,
    }


def send_alerts(trip: Trip, plan: Plan):
    kind = get_kind(trip, plan)
    if kind is None:
        return
    keep_for = KEEP_TRYING
    if kind == "early":  # Wrong once it's time to leave
        keep_for = max(60, int((get_leave_time(trip, plan) - trip.now).total_seconds()))
    message = make_message(trip, plan, kind)
    for device in trip.devices:
        sent = (device["endpoint"], trip.event["id"], trip.event["start"], kind, device["userId"])
        if device[kind]:
            deliver(device, sent, trip.now, message, keep_for)


def check_everyone():
    trips = list_trips()
    for key in plans.keys() - {trip.key for trip in trips}:
        del plans[key]

    # The ones that are ready first, as finding the way takes a while
    waiting = []
    for trip in trips:
        if needs_check(trip, plans.get(trip.key)):
            waiting.append(trip)
        else:
            send_alerts(trip, plans[trip.key])

    stop_at = time.monotonic() + LONGEST_CHECK
    for trip in sorted(waiting, key=lambda trip: trip.start - trip.now):
        if time.monotonic() >= stop_at:
            break
        plans[trip.key] = make_plan(trip, plans.get(trip.key))
        send_alerts(trip, plans[trip.key])
