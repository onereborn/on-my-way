# What every kind of notification needs
import json
import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from database import connect
from notifications import notify
from push import DeviceGone, PushError

LONGEST_SEND = 15  # Seconds, so lots of these can't hold up other people's alerts

log = logging.getLogger("uvicorn.error")


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sentNotifications (
                endpoint TEXT NOT NULL,
                eventId TEXT NOT NULL,
                eventStart TEXT NOT NULL,
                kind TEXT NOT NULL,
                userId TEXT NOT NULL,
                PRIMARY KEY (endpoint, eventId, eventStart, kind)
            )
            """
        )


create_table()


def get_now(zone: str) -> datetime:
    return datetime.now(ZoneInfo(zone)).replace(tzinfo=None, second=0, microsecond=0)


def get_clock(user: sqlite3.Row) -> str:
    return json.loads(user["settings"] or "{}").get("clock", "12")


def write_time(at: datetime, clock: str) -> str:
    if clock == "24":
        return f"{at:%H:%M}"
    return f"{at.hour % 12 or 12}:{at:%M} {at:%p}"


def write_length(minutes: int) -> str:
    hours, minutes = divmod(minutes, 60)
    if not hours:
        return f"{minutes} min"
    return f"{hours} h {minutes} min" if minutes else f"{hours} h"


def shorten(text: str) -> str:
    return text if len(text) <= 80 else f"{text[:79].rstrip()}…"


# False if it was already sent
def mark_sent(sent: tuple, now: datetime) -> bool:
    with closing(connect()) as db, db:
        is_new = db.execute(
            """
            INSERT OR IGNORE INTO sentNotifications (endpoint, eventId, eventStart, kind, userId)
            VALUES (?, ?, ?, ?, ?)
            """,
            sent,
        ).rowcount == 1
        if is_new:
            db.execute(
                "DELETE FROM sentNotifications WHERE userId = ? AND eventStart < ?",
                (sent[-1], (now - timedelta(days=2)).isoformat(timespec="minutes")),
            )
    return is_new


def forget_sent(sent: tuple):
    with closing(connect()) as db, db:
        db.execute(
            """
            DELETE FROM sentNotifications
            WHERE endpoint = ? AND eventId = ? AND eventStart = ? AND kind = ? AND userId = ?
            """,
            sent,
        )


# False if it should be tried again
def deliver(
    device: sqlite3.Row, sent: tuple, now: datetime, message: dict, keep_for: int
) -> bool:
    if not mark_sent(sent, now):
        return True
    try:
        notify(device, message, keep_for)
    except DeviceGone:
        pass
    except PushError as error:
        log.warning("A notification wasn't sent. %s", error)
        if error.try_again:
            forget_sent(sent)
            return False
    return True
