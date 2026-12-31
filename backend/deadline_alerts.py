# Reminds people about their deadlines, the evening before and on the day
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from datetime import time as clock_time

from alerts import LONGEST_SEND, deliver, get_clock, get_now, shorten, write_length, write_time
from database import connect

EVENING = clock_time(18)  # The day before
MORNING = clock_time(9)  # On the day, if it's due any time
EARLIEST = clock_time(8)
BEFORE = timedelta(hours=2)  # On the day, if it has a time
LATE = timedelta(hours=1)


# No time means the end of the day
def get_due(deadline: sqlite3.Row) -> datetime:
    return datetime.fromisoformat(f"{deadline['dueDate']}T{deadline['dueTime'] or '23:59'}")


def get_kind(deadline: sqlite3.Row, now: datetime) -> str | None:
    due = get_due(deadline)
    evening = datetime.combine(due.date() - timedelta(days=1), EVENING)
    on_the_day = datetime.combine(due.date(), MORNING)
    if deadline["dueTime"]:
        on_the_day = max(due - BEFORE, datetime.combine(due.date(), EARLIEST))
    for kind, at in (("deadlineTomorrow", evening), ("deadlineToday", on_the_day)):
        if at <= now < min(at + LATE, due):
            return kind
    return None


def make_message(deadline: sqlite3.Row, kind: str, now: datetime) -> dict:
    due, day = get_due(deadline), "tomorrow" if kind == "deadlineTomorrow" else "today"
    when, body = day, f"Any time {day}."
    if deadline["dueTime"]:
        body = f"By {write_time(due, get_clock(deadline))} {day}."
        if day == "today":
            when = f"in {write_length(int((due - now).total_seconds() // 60))}"
    return {
        "title": f"{shorten(deadline['title'])} is due {when}",
        "body": body,
        "tag": f"deadline {deadline['deadlineId']}",
        "kind": "deadlines",
        "eventId": None,
        "deadlineId": deadline["deadlineId"],
    }


# One row for each device, with the deadline and the device together
def list_deadlines(zone: str, now: datetime) -> list[sqlite3.Row]:
    with closing(connect()) as db:
        return db.execute(
            """
            SELECT notificationDevices.*, users.settings,
                deadlines.id AS deadlineId, title, dueDate, dueTime
            FROM notificationDevices
            JOIN sessions USING (tokenHash, userId)
            JOIN users ON users.id = notificationDevices.userId
            JOIN deadlines ON deadlines.userId = notificationDevices.userId
            WHERE notificationDevices.deadlines AND zone = ? AND expires > ?
                AND NOT done AND dueDate IN (?, ?)
            ORDER BY dueDate, dueTime
            """,
            (
                zone,
                int(time.time()),
                now.date().isoformat(),
                (now.date() + timedelta(days=1)).isoformat(),
            ),
        ).fetchall()


def send_deadlines():
    with closing(connect()) as db:
        zones = db.execute(
            "SELECT DISTINCT zone FROM notificationDevices WHERE deadlines"
        ).fetchall()
    stop_at = time.monotonic() + LONGEST_SEND
    for (zone,) in zones:
        now = get_now(zone)
        for row in list_deadlines(zone, now):
            kind = get_kind(row, now)
            if kind is None:
                continue
            if time.monotonic() >= stop_at:
                return
            due = get_due(row)
            sent = (
                row["endpoint"],
                row["deadlineId"],
                due.isoformat(timespec="minutes"),
                kind,
                row["userId"],
            )
            keep_for = max(60, int((due - now).total_seconds()))
            deliver(row, sent, now, make_message(row, kind, now), keep_for)
