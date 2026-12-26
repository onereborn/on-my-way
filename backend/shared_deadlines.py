import sqlite3
from contextlib import closing
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from accounts import CurrentUser
from database import connect
from deadlines import get_my_deadline
from friends import find_friends, find_person, get_status, to_person
from invites import SendInvites

router = APIRouter()


def check_owner(db: sqlite3.Connection, deadline_id: str, user_id: str):
    if get_my_deadline(db, deadline_id, user_id)["originalId"]:
        raise HTTPException(
            status_code=403, detail="Only the person who made this deadline can share it"
        )


def list_shares(db: sqlite3.Connection, deadline_id: str, user_id: str) -> list[dict]:
    rows = db.execute(
        """
        SELECT users.*, answer FROM deadlineShares JOIN users ON users.id = deadlineShares.userId
        WHERE deadlineId = ?
        ORDER BY users.username
        """,
        (deadline_id,),
    ).fetchall()
    return [
        {**to_person(row, get_status(db, user_id, row["id"])), "answer": row["answer"]}
        for row in rows
    ]


def answer_share(db: sqlite3.Connection, deadline_id: str, user_id: str, answer: str):
    changed = db.execute(
        "UPDATE deadlineShares SET answer = ? WHERE deadlineId = ? AND userId = ?",
        (answer, deadline_id, user_id),
    ).rowcount
    if not changed:
        raise HTTPException(status_code=404, detail="That deadline isn't shared any more")


# Doesn't say whether the owner has done it
def to_offer(row: sqlite3.Row, status: str) -> dict:
    names = ("id", "title", "dueDate", "dueTime", "notes")
    return {
        "answer": row["answer"],
        "from": to_person(row, status),
        "deadline": {name: row["deadline_" + name] for name in names},
    }


@router.get("/api/deadlines/{deadline_id}/shares")
def get_shares(deadline_id: str, user: CurrentUser):
    with closing(connect()) as db:
        check_owner(db, deadline_id, user["id"])
        return list_shares(db, deadline_id, user["id"])


@router.post("/api/deadlines/{deadline_id}/shares", status_code=201)
def share_deadline(deadline_id: str, people: SendInvites, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # avoids races
        check_owner(db, deadline_id, user["id"])
        # Keeps existing answers
        db.executemany(
            "INSERT OR IGNORE INTO deadlineShares (deadlineId, userId) VALUES (?, ?)",
            [(deadline_id, id) for id in find_friends(db, user["id"], people.usernames)],
        )
        return list_shares(db, deadline_id, user["id"])


# They keep their copy, but it stops following this one
@router.delete("/api/deadlines/{deadline_id}/shares/{username}", status_code=204)
def stop_sharing(deadline_id: str, username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        check_owner(db, deadline_id, user["id"])
        ids = (deadline_id, find_person(db, username, user["id"])["id"])
        removed = db.execute(
            "DELETE FROM deadlineShares WHERE deadlineId = ? AND userId = ?", ids
        ).rowcount
        if not removed:
            raise HTTPException(status_code=404, detail="It isn't shared with them")
        db.execute(
            "UPDATE deadlines SET originalId = NULL WHERE originalId = ? AND userId = ?", ids
        )


@router.get("/api/deadlines/shared")
def list_offers(user: CurrentUser):
    with closing(connect()) as db:
        rows = db.execute(
            """
            SELECT users.*, answer, deadlines.id AS deadline_id, title AS deadline_title,
                dueDate AS deadline_dueDate, dueTime AS deadline_dueTime,
                notes AS deadline_notes
            FROM deadlineShares
            JOIN deadlines ON deadlines.id = deadlineShares.deadlineId
            JOIN users ON users.id = deadlines.userId
            WHERE deadlineShares.userId = ?
            ORDER BY dueDate, COALESCE(dueTime, '24:00'), title
            """,
            (user["id"],),
        ).fetchall()
        return [to_offer(row, get_status(db, user["id"], row["id"])) for row in rows]


@router.post("/api/deadlines/shared/{deadline_id}/accept", status_code=204)
def accept_deadline(deadline_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        answer_share(db, deadline_id, user["id"], "accepted")
        # Ignored if they already have a copy
        db.execute(
            """
            INSERT OR IGNORE INTO deadlines
                (id, userId, title, dueDate, dueTime, notes, originalId)
            SELECT ?, ?, title, dueDate, dueTime, notes, id FROM deadlines WHERE id = ?
            """,
            (str(uuid4()), user["id"], deadline_id),
        )


@router.post("/api/deadlines/shared/{deadline_id}/decline", status_code=204)
def decline_deadline(deadline_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        answer_share(db, deadline_id, user["id"], "declined")
        db.execute(
            "DELETE FROM deadlines WHERE originalId = ? AND userId = ?",
            (deadline_id, user["id"]),
        )
