# Tells phones about invites, friend requests and changed events
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime

from alerts import LONGEST_SEND, deliver, get_clock, get_now, shorten, write_time
from database import connect

SETTLE = 60  # Seconds without another change, so a few edits only send one notification
LONGEST_WAIT = 5 * 60  # Seconds, if they keep changing things
GIVE_UP = 60 * 60  # Seconds
ONE_DAY = 24 * 60 * 60


@dataclass
class News:
    rows: list[sqlite3.Row]
    title: str
    body: str
    alike: tuple = ()  # The same for every date of a repeating event
    event_id: str | None = None
    start: str | None = None
    ends: str | None = None  # Nobody needs to know after this


def write_when(start: str, clock: str) -> str:
    at = datetime.fromisoformat(start)
    return f"{at:%a} {at.day} {at:%b} at {write_time(at, clock)}"


def read_request(db: sqlite3.Connection, row: sqlite3.Row, clock: str) -> News | None:
    person = db.execute(
        """
        SELECT username FROM friendships JOIN users ON users.id = fromId
        WHERE fromId = ? AND toId = ? AND NOT accepted
        """,
        (row["aboutId"], row["userId"]),
    ).fetchone()
    if person is None:
        return None
    title = f"{person['username']} wants to be your friend"
    return News([row], title, "Open OnMyWay to answer.")


def read_invite(db: sqlite3.Connection, row: sqlite3.Row, clock: str) -> News | None:
    event = db.execute(
        """
        SELECT events.*, username FROM invites
        JOIN events ON events.id = invites.eventId
        JOIN users ON users.id = events.userId
        WHERE invites.eventId = ? AND invites.userId = ? AND answer = 'waiting' AND NOT skipped
        """,
        (row["aboutId"], row["userId"]),
    ).fetchone()
    if event is None:
        return None
    return News(
        [row],
        f"{event['username']} invited you to {shorten(event['title'])}",
        f"{write_when(event['start'], clock)}, at {shorten(event['place'])}.",
        event_id=event["id"],
        start=event["start"],
        ends=event["end"] or event["start"],
    )


def list_differences(old: sqlite3.Row, new: sqlite3.Row, clock: str) -> list[str]:
    different = []
    if new["start"] != old["start"]:
        different.append(f"on {write_when(new['start'], clock)}")
    elif new["end"] and new["end"] != old["end"]:
        different.append(f"ending at {write_time(datetime.fromisoformat(new['end']), clock)}")
    if new["place"] != old["place"]:
        different.append(f"at {shorten(new['place'])}")
    if new["title"] != old["title"]:
        different.append(f"called {shorten(new['title'])}")
    return different


def read_change(db: sqlite3.Connection, old: sqlite3.Row, clock: str) -> News | None:
    new = db.execute(
        "SELECT * FROM events WHERE hostEventId = ? AND userId = ?",
        (old["aboutId"], old["userId"]),
    ).fetchone()
    if new is None and db.execute(
        "SELECT 1 FROM events WHERE id = ?", (old["aboutId"],)
    ).fetchone():
        return None  # They aren't going any more

    name, alike = shorten(old["title"]), ()
    if new is None or new["skipped"]:
        if old["skipped"]:
            return None
        title, body = f"{name} is cancelled", f"It was on {write_when(old['start'], clock)}."
    elif old["skipped"]:
        when = write_when(new["start"], clock)
        title, body = f"{name} is back on", f"It's on {when}, at {shorten(new['place'])}."
    else:
        different = list_differences(old, new, clock)
        if not different:
            return None
        title, body = f"{name} has changed", f"It's now {', '.join(different)}."
        moved = new["start"] != old["start"]
        alike = (moved, *different[moved:])
    start = new["start"] if new else old["start"]
    ends = max(event["end"] or event["start"] for event in (old, new) if event)
    return News([old], title, body, alike, new and new["id"], start, ends)


READERS = {"friendRequests": read_request, "invites": read_invite, "changes": read_change}


# So a weekly event only sends one, not one for every week
def group_news(found: list[News]) -> list[News]:
    groups = defaultdict(list)
    for news in found:
        groups[news.title, news.alike].append(news)
    together = []
    for group in groups.values():
        first, *others = sorted(group, key=lambda news: news.start or "")
        if others:
            first.body += f" {len(others)} more {'date' if len(others) == 1 else 'dates'} too."
            first.rows += [row for news in others for row in news.rows]
        together.append(first)
    return together


# False if it should be tried again
def send(news: News, devices: list[sqlite3.Row]) -> bool:
    kind, about_id = news.rows[0]["kind"], news.rows[0]["aboutId"]
    message = {
        "title": news.title,
        "body": news.body,
        "tag": f"{kind} {about_id}",
        "kind": kind,
        "eventId": news.event_id,
    }
    worked = True
    for device in devices:
        now, keep_for = get_now(device["zone"]), ONE_DAY
        if news.ends:
            left = int((datetime.fromisoformat(news.ends) - now).total_seconds())
            keep_for = max(60, min(ONE_DAY, left))
        # Asking again on the same day, or inviting them to the same thing, doesn't send another
        start = news.start or now.date().isoformat()
        sent = (device["endpoint"], about_id, start, kind, device["userId"])
        worked = deliver(device, sent, now, message, keep_for) and worked
    return worked


def forget_news(rows: list[sqlite3.Row]):
    with closing(connect()) as db, db:
        for row in rows:
            ids = (row["userId"], row["kind"], row["aboutId"])
            # Stays if it changed again while this was being sent
            db.execute(
                "DELETE FROM news WHERE userId = ? AND kind = ? AND aboutId = ? AND addedAt = ?",
                (*ids, row["addedAt"]),
            )
            if row["kind"] == "changes":  # The next change is news too
                db.execute(
                    "DELETE FROM sentNotifications WHERE userId = ? AND kind = ? AND eventId = ?",
                    ids,
                )


def send_to_person(user_id: str, rows: list[sqlite3.Row]):
    with closing(connect()) as db:
        user = db.execute("SELECT settings FROM users WHERE id = ?", (user_id,)).fetchone()
        devices = db.execute(
            """
            SELECT notificationDevices.* FROM notificationDevices
            JOIN sessions USING (tokenHash, userId) WHERE userId = ? AND expires > ?
            """,
            (user_id, int(time.time())),
        ).fetchall()
        found = [READERS[row["kind"]](db, row, get_clock(user)) for row in rows]

    now = get_now(devices[0]["zone"]).isoformat() if devices else ""
    ready = [news for news in found if news and (news.ends is None or news.ends > now)]
    wanted = {id(row) for news in ready for row in news.rows}
    forget_news([row for row in rows if id(row) not in wanted])
    for news in group_news(ready):
        kind = news.rows[0]["kind"]
        worked = send(news, [device for device in devices if device[kind]])
        if worked or time.time() - news.rows[0]["addedAt"] > GIVE_UP:
            forget_news(news.rows)


# Changes wait until there haven't been any more for a bit
def list_ready(rows: list[sqlite3.Row]) -> list[sqlite3.Row]:
    ages = [time.time() - row["addedAt"] for row in rows if row["kind"] == "changes"]
    if ages and min(ages) < SETTLE and max(ages) < LONGEST_WAIT:
        return [row for row in rows if row["kind"] != "changes"]
    return rows


def send_news():
    with closing(connect()) as db:
        rows = db.execute("SELECT * FROM news ORDER BY addedAt").fetchall()
    people = defaultdict(list)
    for row in rows:
        people[row["userId"]].append(row)

    stop_at = time.monotonic() + LONGEST_SEND
    for user_id, theirs in people.items():
        if time.monotonic() >= stop_at:
            break
        ready = list_ready(theirs)
        if ready:
            send_to_person(user_id, ready)
