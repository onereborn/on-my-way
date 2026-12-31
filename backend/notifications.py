# Phone notifications are off until someone turns them on, separately for each device
import sqlite3
import time
from contextlib import closing

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from accounts import CurrentUser, SessionCookie, hash_token
from calendar_file import find_zone
from database import connect
from push import (
    DeviceGone,
    PushError,
    get_public_key,
    is_push_address,
    read_public_key,
    send,
    to_bytes,
)

router = APIRouter()

MOST_DEVICES = 10  # Per person
NEW_FOR = 10 * 60  # Seconds
CHOICES = {
    "early": True,
    "leaveNow": True,
    "invites": False,
    "friendRequests": False,
    "changes": False,
    "deadlines": False,
}


# For a few seconds, Google can say that a new device is gone
class NotReady(PushError):
    pass


class Keys(BaseModel):
    p256dh: str = Field(max_length=100)
    auth: str = Field(max_length=30)

    @field_validator("p256dh")
    @classmethod
    def check_key(cls, key: str) -> str:
        read_public_key(key)
        return key

    @field_validator("auth")
    @classmethod
    def check_auth(cls, auth: str) -> str:
        if len(to_bytes(auth)) != 16:
            raise ValueError("That isn't a real key")
        return auth


# The browser's own address for this device. Secret, so it's never in ours
class Device(BaseModel):
    endpoint: str = Field(max_length=2000)


class DeviceNow(Device):
    zone: str = Field(max_length=100)  # e.g. Europe/London

    @field_validator("zone")
    @classmethod
    def check_zone(cls, zone: str) -> str:
        if find_zone(zone) is None:
            raise ValueError("We don't know that time zone")
        return zone


# What the browser's subscription.toJSON() gives, plus these
class TurnOn(DeviceNow):
    keys: Keys
    early: bool = True  # alertMinutes before they have to leave
    leaveNow: bool = True  # When they have to leave
    invites: bool = False
    friendRequests: bool = False
    changes: bool = False  # When an event they're going to is changed or cancelled
    deadlines: bool = False

    @model_validator(mode="after")
    def check_choices(self):
        if not any(getattr(self, choice) for choice in CHOICES):
            raise ValueError("Pick at least one, or turn notifications off")
        return self


def create_table():
    with closing(connect()) as db, db:
        # Only used while that login lasts, so logging out stops them
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS notificationDevices (
                endpoint TEXT PRIMARY KEY,
                userId TEXT NOT NULL,
                tokenHash TEXT NOT NULL,
                p256dh TEXT NOT NULL,
                auth TEXT NOT NULL,
                zone TEXT NOT NULL,
                early INTEGER NOT NULL,
                leaveNow INTEGER NOT NULL,
                addedAt INTEGER NOT NULL,
                invites INTEGER NOT NULL DEFAULT 0,
                friendRequests INTEGER NOT NULL DEFAULT 0,
                changes INTEGER NOT NULL DEFAULT 0,
                deadlines INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        # Columns added later
        columns = [row["name"] for row in db.execute("PRAGMA table_info(notificationDevices)")]
        for column in ("invites", "friendRequests", "changes", "deadlines"):
            if column not in columns:
                db.execute(
                    f"ALTER TABLE notificationDevices ADD COLUMN {column} "
                    "INTEGER NOT NULL DEFAULT 0"
                )


create_table()


def to_choices(device: sqlite3.Row | None) -> dict:
    if device is None:
        return {"on": False, **CHOICES}
    return {"on": True, **{choice: bool(device[choice]) for choice in CHOICES}}


def get_device(db: sqlite3.Connection, endpoint: str, user_id: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM notificationDevices WHERE endpoint = ? AND userId = ?", (endpoint, user_id)
    ).fetchone()


# Raises DeviceGone, after forgetting it, or PushError
def notify(device: sqlite3.Row, message: dict, keep_for: int):
    endpoint, added_at = device["endpoint"], device["addedAt"]
    try:
        send(endpoint, device["p256dh"], device["auth"], message, message["tag"], keep_for)
    except DeviceGone:
        if time.time() - added_at < NEW_FOR:
            raise NotReady("A new device isn't ready yet", True)
        with closing(connect()) as db, db:
            db.execute(
                "DELETE FROM notificationDevices WHERE endpoint = ? AND addedAt = ?",
                (endpoint, added_at),
            )
        raise


# For pushManager.subscribe({ applicationServerKey })
@router.get("/api/notifications/key")
def get_notification_key(user: CurrentUser):
    return {"key": get_public_key()}


@router.put("/api/notifications")
def turn_on(device: TurnOn, user: CurrentUser, session: SessionCookie = None):
    if not is_push_address(device.endpoint):
        raise HTTPException(status_code=400, detail="We can't send notifications to this browser")
    with closing(connect()) as db, db:
        # Also replaces anyone else who used this device
        db.execute(
            """
            INSERT OR REPLACE INTO notificationDevices
                (endpoint, userId, tokenHash, p256dh, auth, zone, early, leaveNow,
                invites, friendRequests, changes, deadlines, addedAt)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                device.endpoint,
                user["id"],
                hash_token(session or ""),
                device.keys.p256dh,
                device.keys.auth,
                device.zone,
                device.early,
                device.leaveNow,
                device.invites,
                device.friendRequests,
                device.changes,
                device.deadlines,
                int(time.time()),
            ),
        )
        db.execute(
            """
            DELETE FROM notificationDevices WHERE userId = ?1 AND rowid NOT IN (
                SELECT rowid FROM notificationDevices WHERE userId = ?1
                ORDER BY rowid DESC LIMIT ?2
            )
            """,
            (user["id"], MOST_DEVICES),
        )
        return to_choices(get_device(db, device.endpoint, user["id"]))


# For each time the website opens. Keeps them on after logging in again, and in the right time zone
@router.post("/api/notifications/check")
def check_device(device: DeviceNow, user: CurrentUser, session: SessionCookie = None):
    with closing(connect()) as db, db:
        db.execute(
            """
            UPDATE notificationDevices SET tokenHash = ?, zone = ?
            WHERE endpoint = ? AND userId = ?
            """,
            (hash_token(session or ""), device.zone, device.endpoint, user["id"]),
        )
        return to_choices(get_device(db, device.endpoint, user["id"]))


@router.post("/api/notifications/off", status_code=204)
def turn_off(device: Device, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute(
            "DELETE FROM notificationDevices WHERE endpoint = ? AND userId = ?",
            (device.endpoint, user["id"]),
        )


# Every device
@router.delete("/api/notifications", status_code=204)
def turn_off_everywhere(user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("DELETE FROM notificationDevices WHERE userId = ?", (user["id"],))


@router.post("/api/notifications/test", status_code=204)
def send_test(device: Device, user: CurrentUser):
    with closing(connect()) as db:
        row = get_device(db, device.endpoint, user["id"])
    if row is None:
        raise HTTPException(status_code=404, detail="Notifications are off on this device")
    message = {
        "title": "Notifications are on",
        "body": "They'll look like this one.",
        "tag": "test",
        "kind": "test",
        "eventId": None,
    }
    for wait in (1, 2, 3, 4, 0):
        try:
            return notify(row, message, 60)
        except NotReady:
            time.sleep(wait)
        except DeviceGone:
            raise HTTPException(
                status_code=409,
                detail="This device stopped taking notifications. Turn them on again",
            )
        except PushError:
            break
    raise HTTPException(
        status_code=502, detail="We couldn't send the notification. Try again in a minute"
    )
