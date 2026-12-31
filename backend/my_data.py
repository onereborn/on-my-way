# Everything saved about whoever is logged in, as one file
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Response

from accounts import CurrentUser
from database import connect

router = APIRouter()

LEFT_OUT = (
    "Your password, login codes and private links aren't in this file, in case someone else "
    "opens it. Neither are things other people have done, like blocking or reporting someone."
)
YES_OR_NO = {
    "skipped", "done", "saidLeft",
    "early", "leaveNow", "invites", "friendRequests", "changes", "deadlines",
}
TIMES = {"checkedAt", "addedAt", "expires", "sentAt"}  # Saved as seconds since 1970


# Their username, unless they've blocked whoever is asking
def name_of(column: str) -> str:
    return f"""(
        SELECT username FROM users WHERE users.id = {column} AND NOT EXISTS (
            SELECT 1 FROM blocks WHERE blocks.userId = users.id AND blockedId = :me
        )
    )"""


def to_time(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def find(db: sqlite3.Connection, me: str, query: str) -> list[dict]:
    found = []
    for row in db.execute(query, {"me": me}):
        item = {}
        for name, value in zip(row.keys(), row):
            if value is None:
                continue
            if name in YES_OR_NO:
                value = bool(value)
            elif name in TIMES:
                value = to_time(value)
            item[name] = value
        found.append(item)
    return found


# Moves each row into the list of the event, deadline or group it belongs to
def add_to(items: list[dict], name: str, rows: list[dict]):
    lists = {item["id"]: item.setdefault(name, []) for item in items}
    for row in rows:
        lists[row.pop("belongsTo")].append(row)


def list_events(db: sqlite3.Connection, me: str) -> list[dict]:
    events = find(
        db,
        me,
        f"""
        SELECT events.id, title, place, start, "end", lat, lng, type, notes, sharedWith, skipped,
            travelMinutes, readyMinutes, travel, seriesId, fileId AS timetableId,
            {name_of("(SELECT userId FROM events AS hosted WHERE hosted.id = events.hostEventId)")}
                AS host
        FROM events WHERE userId = :me ORDER BY start
        """,
    )
    mine = "JOIN events ON events.id = eventId AND events.userId = :me"
    guests = find(
        db,
        me,
        f"""
        SELECT eventId AS belongsTo, {name_of("invites.userId")} AS username, answer
        FROM invites {mine} ORDER BY username
        """,
    )
    removed = find(
        db,
        me,
        f"""
        SELECT eventId AS belongsTo, {name_of("removedGuests.userId")} AS username
        FROM removedGuests {mine} ORDER BY username
        """,
    )
    options = find(
        db,
        me,
        f"""
        SELECT eventId AS belongsTo, voteOptions.start, voteOptions."end", voteOptions.place,
            voteOptions.lat, voteOptions.lng
        FROM voteOptions {mine} ORDER BY position
        """,
    )
    add_to(events, "guests", [guest for guest in guests if "username" in guest])
    add_to(events, "removedGuests", [guest for guest in removed if "username" in guest])
    add_to(events, "voteOptions", options)
    return events


# What they've said about events, their own or someone else's
def list_answers(db: sqlite3.Connection, me: str) -> dict:
    event = "events.title AS event, events.start AS eventStart"
    return {
        "invites": find(
            db,
            me,
            f"""
            SELECT {event}, events.place, {name_of("events.userId")} AS host, answer
            FROM invites JOIN events ON events.id = eventId
            WHERE invites.userId = :me ORDER BY events.start
            """,
        ),
        "votes": find(
            db,
            me,
            f"""
            SELECT {event}, voteOptions.start, voteOptions."end", voteOptions.place
            FROM votes JOIN voteOptions ON voteOptions.id = optionId
            JOIN events ON events.id = eventId
            WHERE votes.userId = :me ORDER BY events.start, position
            """,
        ),
        "updates": find(
            db,
            me,
            f"""
            SELECT {event}, status, minutesLate
            FROM updates JOIN events ON events.id = eventId
            WHERE updates.userId = :me ORDER BY events.start
            """,
        ),
        "lifts": find(
            db,
            me,
            f"""
            SELECT {event}, seats, note, {name_of("driverId")} AS driver
            FROM lifts JOIN events ON events.id = eventId
            WHERE lifts.userId = :me ORDER BY events.start
            """,
        ),
        "meetingHalfway": find(
            db,
            me,
            f"""
            SELECT {event}, meetStarts.lat, meetStarts.lng, mode
            FROM meetStarts JOIN events ON events.id = eventId
            WHERE meetStarts.userId = :me ORDER BY events.start
            """,
        ),
    }


def list_deadlines(db: sqlite3.Connection, me: str) -> dict:
    owner = name_of(
        "(SELECT userId FROM deadlines AS original WHERE original.id = deadlines.originalId)"
    )
    deadlines = find(
        db,
        me,
        f"""
        SELECT id, title, dueDate, dueTime, notes, done, {owner} AS sharedBy
        FROM deadlines WHERE userId = :me ORDER BY dueDate, title
        """,
    )
    shares = find(
        db,
        me,
        f"""
        SELECT deadlineId AS belongsTo, {name_of("deadlineShares.userId")} AS username, answer
        FROM deadlineShares JOIN deadlines ON deadlines.id = deadlineId
        WHERE deadlines.userId = :me ORDER BY username
        """,
    )
    add_to(deadlines, "sharedWith", [share for share in shares if "username" in share])
    return {
        "deadlines": deadlines,
        "deadlinesSharedWithYou": find(
            db,
            me,
            f"""
            SELECT title, dueDate, dueTime, deadlines.notes,
                {name_of("deadlines.userId")} AS sharedBy, answer
            FROM deadlineShares JOIN deadlines ON deadlines.id = deadlineId
            WHERE deadlineShares.userId = :me ORDER BY dueDate, title
            """,
        ),
    }


def list_people(db: sqlite3.Connection, me: str) -> dict:
    def names(query: str) -> list[str]:
        return sorted(row["username"] for row in find(db, me, query) if "username" in row)

    groups = find(
        db, me, "SELECT id, name FROM friendGroups WHERE userId = :me ORDER BY name"
    )
    members = find(
        db,
        me,
        f"""
        SELECT groupId AS belongsTo, {name_of("friendId")} AS username
        FROM groupMembers JOIN friendGroups ON friendGroups.id = groupId
        WHERE friendGroups.userId = :me ORDER BY username
        """,
    )
    add_to(groups, "people", [member for member in members if "username" in member])
    asked = f"SELECT {name_of('toId')} AS username FROM friendships WHERE fromId = :me"
    was_asked = f"SELECT {name_of('fromId')} AS username FROM friendships WHERE toId = :me"
    selected = f"SELECT {name_of('friendId')} AS username FROM selectedFriends WHERE userId = :me"
    # Shown even if they've blocked each other, as it's this person's own list
    blocked = """
        SELECT username FROM blocks JOIN users ON users.id = blockedId WHERE userId = :me
    """
    return {
        "friends": names(f"{asked} AND accepted UNION {was_asked} AND accepted"),
        "friendRequestsSent": names(f"{asked} AND NOT accepted"),
        "friendRequestsReceived": names(f"{was_asked} AND NOT accepted"),
        "selectedFriends": names(selected),
        "groups": groups,
        "blocked": names(blocked),
        "reportsSent": find(
            db,
            me,
            """
            SELECT username, reason, details, sentAt FROM reports
            WHERE fromId = :me ORDER BY sentAt
            """,
        ),
    }


def list_travel(db: sqlite3.Connection, me: str) -> dict:
    ways = find(
        db,
        me,
        """
        SELECT mode, fromLat, fromLng, toLat, toLng, onlyOn, route FROM ways WHERE userId = :me
        """,
    )
    trips = find(
        db,
        me,
        """
        SELECT title AS event, fromLat, fromLng, seenAt, leftAt, saidLeft, arrivedAt,
            reportedAt, status, arriveAt
        FROM trips LEFT JOIN events ON events.id = eventId WHERE trips.userId = :me
        """,
    )
    return {
        "lastTrip": trips[0] if trips else None,
        "onTime": find(
            db,
            me,
            """
            SELECT title, place, start, mode, minutesLate, leftLate FROM onTime
            WHERE userId = :me ORDER BY start
            """,
        ),
        "pickedWays": [{**way, "route": json.loads(way["route"])} for way in ways],
    }


def list_links(db: sqlite3.Connection, me: str) -> dict:
    links = find(
        db,
        me,
        "SELECT url, zone, lat, lng, checkedAt, problem FROM timetableLinks WHERE userId = :me",
    )
    # The rest of the address can open the timetable without a login
    timetables = [
        {"website": urlsplit(link.pop("url")).hostname, **link} for link in links
    ]
    classes = find(
        db,
        me,
        """
        SELECT title, place, start, "end", lat, lng FROM linkedClasses
        WHERE userId = :me ORDER BY start
        """,
    )
    calendars = find(db, me, "SELECT zone FROM calendarLinks WHERE userId = :me")
    return {
        "timetableLink": {**timetables[0], "classes": classes} if timetables else None,
        "calendarLink": calendars[0] if calendars else None,
        "eventsWithAnInviteLink": [
            row["title"]
            for row in find(
                db,
                me,
                """
                SELECT title FROM eventLinks JOIN events ON events.id = eventId
                WHERE userId = :me ORDER BY start
                """,
            )
        ],
    }


def list_devices(db: sqlite3.Connection, me: str) -> dict:
    return {
        "loginsRunOut": [
            row["expires"]
            for row in find(
                db, me, "SELECT expires FROM sessions WHERE userId = :me ORDER BY expires"
            )
        ],
        "notificationDevices": find(
            db,
            me,
            """
            SELECT zone, early, leaveNow, invites, friendRequests, changes, deadlines, addedAt
            FROM notificationDevices WHERE userId = :me
            """,
        ),
        "notificationsWaiting": find(
            db,
            me,
            """
            SELECT kind, title, place, start, "end", skipped, addedAt
            FROM news WHERE userId = :me ORDER BY addedAt
            """,
        ),
        "notificationsSent": find(
            db,
            me,
            """
            SELECT COALESCE(events.title, deadlines.title) AS event, eventStart, kind
            FROM sentNotifications
            LEFT JOIN events ON events.userId = :me AND eventId IN (events.id, hostEventId)
            LEFT JOIN deadlines ON deadlines.id = eventId
            WHERE sentNotifications.userId = :me ORDER BY eventStart
            """,
        ),
    }


@router.get("/api/me/data")
def download_my_data(user: CurrentUser):
    me = user["id"]
    with closing(connect()) as db:
        db.execute("BEGIN")  # So nothing changes halfway through
        data = {
            "savedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "leftOut": LEFT_OUT,
            "account": {name: value for name, value in user.items() if name != "id"},
            **list_people(db, me),
            "events": list_events(db, me),
            **list_answers(db, me),
            **list_deadlines(db, me),
            **list_travel(db, me),
            **list_links(db, me),
            **list_devices(db, me),
        }
    return Response(
        json.dumps(data, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="onmyway-data.json"',
            "Cache-Control": "no-store",
        },
    )
