# Groups of friends someone has saved, like "Football team". Only the person who made a group can
# see it, so nobody finds out which groups they're in.
import sqlite3
from contextlib import closing
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from accounts import CurrentUser
from database import connect
from friends import find_friends, to_person

router = APIRouter()

MOST_GROUPS = 50  # For each person.


class NewGroup(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    usernames: list[str] = Field(min_length=1, max_length=100)


# ---------- Database ----------

def create_tables():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS friendGroups (
                id TEXT PRIMARY KEY,
                userId TEXT NOT NULL,
                name TEXT NOT NULL COLLATE NOCASE,
                UNIQUE (userId, name)
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS groupMembers (
                groupId TEXT NOT NULL,
                friendId TEXT NOT NULL,
                PRIMARY KEY (groupId, friendId)
            )
            """
        )


create_tables()


# ---------- Helpers ----------

def to_group(db: sqlite3.Connection, group_id: str, name: str) -> dict:
    rows = db.execute(
        """
        SELECT users.* FROM groupMembers JOIN users ON users.id = groupMembers.friendId
        WHERE groupMembers.groupId = ?
        ORDER BY users.username
        """,
        (group_id,),
    ).fetchall()
    return {"id": group_id, "name": name, "people": [to_person(row, "friends") for row in rows]}


def set_members(db: sqlite3.Connection, group_id: str, user_id: str, usernames: list[str]):
    ids = find_friends(db, user_id, usernames)
    db.execute("DELETE FROM groupMembers WHERE groupId = ?", (group_id,))
    db.executemany(
        "INSERT INTO groupMembers (groupId, friendId) VALUES (?, ?)",
        [(group_id, friend_id) for friend_id in ids],
    )


# ---------- Addresses the website can call ----------

@router.get("/api/groups")
def list_groups(user: CurrentUser):
    with closing(connect()) as db:
        rows = db.execute(
            "SELECT * FROM friendGroups WHERE userId = ? ORDER BY name", (user["id"],)
        ).fetchall()
        return [to_group(db, row["id"], row["name"]) for row in rows]


@router.post("/api/groups", status_code=201)
def add_group(group: NewGroup, user: CurrentUser):
    group_id = str(uuid4())
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So adding two at once can't go over the limit.
        count = db.execute(
            "SELECT count(*) FROM friendGroups WHERE userId = ?", (user["id"],)
        ).fetchone()[0]
        if count >= MOST_GROUPS:
            raise HTTPException(
                status_code=400, detail=f"You can only have {MOST_GROUPS} groups"
            )
        try:
            db.execute(
                "INSERT INTO friendGroups (id, userId, name) VALUES (?, ?, ?)",
                (group_id, user["id"], group.name),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="You already have a group called that")
        set_members(db, group_id, user["id"], group.usernames)
        return to_group(db, group_id, group.name)


# Swaps the name and everyone in the group for these.
@router.put("/api/groups/{group_id}")
def edit_group(group_id: str, group: NewGroup, user: CurrentUser):
    with closing(connect()) as db, db:
        try:
            changed = db.execute(
                "UPDATE friendGroups SET name = ? WHERE id = ? AND userId = ?",
                (group.name, group_id, user["id"]),
            ).rowcount
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="You already have a group called that")
        if not changed:
            raise HTTPException(status_code=404, detail="Group not found")
        set_members(db, group_id, user["id"], group.usernames)
        return to_group(db, group_id, group.name)


# Anyone already invited to an event stays invited.
@router.delete("/api/groups/{group_id}", status_code=204)
def delete_group(group_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        deleted = db.execute(
            "DELETE FROM friendGroups WHERE id = ? AND userId = ?", (group_id, user["id"])
        ).rowcount
        if not deleted:
            raise HTTPException(status_code=404, detail="Group not found")
        db.execute("DELETE FROM groupMembers WHERE groupId = ?", (group_id,))
