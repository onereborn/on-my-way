import sqlite3
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from accounts import CurrentUser, to_picture
from database import connect

router = APIRouter()


class FriendRequest(BaseModel):
    username: str = Field(min_length=1, max_length=20)


class SelectedFriends(BaseModel):
    usernames: list[str] = Field(max_length=500)


# ---------- Database ----------

def create_table():
    with closing(connect()) as db, db:
        # One row for each pair. It starts as a request, and accepting it makes them friends.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS friendships (
                fromId TEXT NOT NULL,
                toId TEXT NOT NULL,
                accepted INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        # Stops a pair having two rows, whichever of them asked.
        db.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS onePerPair
            ON friendships (min(fromId, toId), max(fromId, toId))
            """
        )
        # The friends someone has picked to see their "selected friends" events.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS selectedFriends (
                userId TEXT NOT NULL,
                friendId TEXT NOT NULL,
                PRIMARY KEY (userId, friendId)
            )
            """
        )
        # userId has blocked blockedId. See blocks.py.
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS blocks (
                userId TEXT NOT NULL,
                blockedId TEXT NOT NULL,
                PRIMARY KEY (userId, blockedId)
            )
            """
        )


create_table()


# ---------- Helpers ----------

def to_person(row: sqlite3.Row, status: str) -> dict:
    # What other people can see. Never add their email or home address here.
    return {"username": row["username"], "picture": to_picture(row), "status": status}


def has_blocked(db: sqlite3.Connection, user_id: str, blocked_id: str) -> bool:
    row = db.execute(
        "SELECT 1 FROM blocks WHERE userId = ? AND blockedId = ?", (user_id, blocked_id)
    ).fetchone()
    return row is not None


def find_person(db: sqlite3.Connection, username: str, my_id: str) -> sqlite3.Row:
    person = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    # Someone who's blocked you looks the same as a username nobody has.
    if person is None or has_blocked(db, person["id"], my_id):
        raise HTTPException(status_code=404, detail="Nobody has that username")
    return person


def get_status(db: sqlite3.Connection, my_id: str, their_id: str) -> str:
    if my_id == their_id:
        return "you"
    row = db.execute(
        "SELECT * FROM friendships WHERE (fromId = ? AND toId = ?) OR (fromId = ? AND toId = ?)",
        (my_id, their_id, their_id, my_id),
    ).fetchone()
    if row is None:
        return "none"
    if row["accepted"]:
        return "friends"
    return "sent" if row["fromId"] == my_id else "received"


def find_friends(db: sqlite3.Connection, user_id: str, usernames: list[str]) -> set[str]:
    ids = set()
    for username in usernames:
        person = find_person(db, username, user_id)
        if get_status(db, user_id, person["id"]) != "friends":
            raise HTTPException(status_code=400, detail=f"{username} isn't your friend")
        ids.add(person["id"])
    return ids


# Stops two people being friends, and takes them out of each other's groups and events. Says
# whether they were friends, or one of them had asked.
def cut_ties(db: sqlite3.Connection, my_id: str, their_id: str) -> bool:
    removed = db.execute(
        "DELETE FROM friendships WHERE (fromId = ? AND toId = ?) OR (fromId = ? AND toId = ?)",
        (my_id, their_id, their_id, my_id),
    ).rowcount
    for guest_id, host_id in ((my_id, their_id), (their_id, my_id)):
        ids = (guest_id, host_id)
        # If they become friends again later, they have to be picked again.
        db.execute("DELETE FROM selectedFriends WHERE friendId = ? AND userId = ?", ids)
        groups = "(SELECT id FROM friendGroups WHERE userId = ?)"
        db.execute(f"DELETE FROM groupMembers WHERE friendId = ? AND groupId IN {groups}", ids)
        hosted = "(SELECT id FROM events WHERE userId = ?)"
        db.execute(f"DELETE FROM invites WHERE userId = ? AND eventId IN {hosted}", ids)
        db.execute(f"DELETE FROM updates WHERE userId = ? AND eventId IN {hosted}", ids)
        db.execute(f"DELETE FROM events WHERE userId = ? AND hostEventId IN {hosted}", ids)
    return removed == 1


def accept_request(db: sqlite3.Connection, from_id: str, to_id: str) -> bool:
    accepted = db.execute(
        "UPDATE friendships SET accepted = 1 WHERE fromId = ? AND toId = ? AND accepted = 0",
        (from_id, to_id),
    ).rowcount
    return accepted == 1


def list_selected(db: sqlite3.Connection, user_id: str) -> list[dict]:
    rows = db.execute(
        """
        SELECT users.* FROM selectedFriends JOIN users ON users.id = selectedFriends.friendId
        WHERE selectedFriends.userId = ?
        ORDER BY users.username
        """,
        (user_id,),
    ).fetchall()
    return [to_person(row, "friends") for row in rows]


def verified_user(user: CurrentUser) -> dict:
    # Makes it harder to add people from a fake account.
    if not user["verified"]:
        raise HTTPException(status_code=403, detail="Confirm your email before adding friends")
    return user


VerifiedUser = Annotated[dict, Depends(verified_user)]


# ---------- Addresses the website can call ----------

@router.get("/api/people/{username}")
def get_person(username: str, user: CurrentUser):
    with closing(connect()) as db:
        person = find_person(db, username, user["id"])
        return to_person(person, get_status(db, user["id"], person["id"]))


@router.get("/api/friends")
def list_friends(user: CurrentUser):
    people = {"friends": [], "received": [], "sent": []}
    with closing(connect()) as db:
        rows = db.execute(
            """
            SELECT users.*, friendships.fromId, friendships.accepted
            FROM friendships JOIN users
            ON users.id = CASE WHEN fromId = ? THEN toId ELSE fromId END
            WHERE fromId = ? OR toId = ?
            ORDER BY users.username
            """,
            (user["id"], user["id"], user["id"]),
        ).fetchall()
    for row in rows:
        if row["accepted"]:
            status = "friends"
        else:
            status = "sent" if row["fromId"] == user["id"] else "received"
        people[status].append(to_person(row, status))
    return people


@router.post("/api/friends", status_code=201)
def add_friend(request: FriendRequest, user: VerifiedUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So they can't block you halfway through.
        person = find_person(db, request.username, user["id"])
        if person["id"] == user["id"]:
            raise HTTPException(status_code=400, detail="You can't add yourself")
        if has_blocked(db, user["id"], person["id"]):
            raise HTTPException(
                status_code=403, detail=f"Unblock {person['username']} before adding them"
            )

        # If they already asked you, asking them back makes you friends.
        if accept_request(db, person["id"], user["id"]):
            return to_person(person, "friends")
        try:
            db.execute(
                "INSERT INTO friendships (fromId, toId) VALUES (?, ?)",
                (user["id"], person["id"]),
            )
        except sqlite3.IntegrityError:
            friends = get_status(db, user["id"], person["id"]) == "friends"
            raise HTTPException(
                status_code=409,
                detail="You're already friends" if friends else "You've already asked them",
            )
        return to_person(person, "sent")


@router.post("/api/friends/{username}/accept")
def accept_friend(username: str, user: VerifiedUser):
    with closing(connect()) as db, db:
        person = find_person(db, username, user["id"])
        if not accept_request(db, person["id"], user["id"]):
            raise HTTPException(status_code=404, detail="That request isn't there any more")
        return to_person(person, "friends")


# Removes a friend, says no to a request, or takes back one you sent.
@router.delete("/api/friends/{username}", status_code=204)
def remove_friend(username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        person = find_person(db, username, user["id"])
        removed = cut_ties(db, user["id"], person["id"])
    if not removed:
        raise HTTPException(status_code=404, detail="They aren't in your friends or requests")


@router.get("/api/me/selected-friends")
def get_selected(user: CurrentUser):
    with closing(connect()) as db:
        return list_selected(db, user["id"])


# Swaps the whole group for this one. It's used until they change it again.
@router.put("/api/me/selected-friends")
def set_selected(selected: SelectedFriends, user: CurrentUser):
    with closing(connect()) as db, db:
        ids = find_friends(db, user["id"], selected.usernames)
        db.execute("DELETE FROM selectedFriends WHERE userId = ?", (user["id"],))
        db.executemany(
            "INSERT INTO selectedFriends (userId, friendId) VALUES (?, ?)",
            [(user["id"], friend_id) for friend_id in ids],
        )
        return list_selected(db, user["id"])
