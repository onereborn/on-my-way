import sqlite3
from contextlib import closing
from datetime import date, time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints, field_validator

from accounts import CurrentUser
from database import connect

router = APIRouter()


class Deadline(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    dueDate: date
    dueTime: time | None = None  # None = any time that day
    # None = unchanged
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    done: bool | None = None

    @field_validator("dueDate")
    @classmethod
    def check_year(cls, value: date) -> date:
        if not 2000 <= value.year < 2100:
            raise ValueError("Check the year")
        return value

    @field_validator("dueTime")
    @classmethod
    def check_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("Send times like 09:00")
        return value


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS deadlines (
                id TEXT PRIMARY KEY,
                userId TEXT NOT NULL,
                title TEXT NOT NULL,
                dueDate TEXT NOT NULL,
                dueTime TEXT,
                notes TEXT NOT NULL DEFAULT '',
                done INTEGER NOT NULL DEFAULT 0,
                originalId TEXT
            )
            """
        )
        # Column added later
        columns = [row["name"] for row in db.execute("PRAGMA table_info(deadlines)")]
        if "originalId" not in columns:
            db.execute("ALTER TABLE deadlines ADD COLUMN originalId TEXT")
        db.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS oneDeadlineEach
            ON deadlines (originalId, userId) WHERE originalId IS NOT NULL
            """
        )
        # answer is waiting, accepted or declined
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS deadlineShares (
                deadlineId TEXT NOT NULL,
                userId TEXT NOT NULL,
                answer TEXT NOT NULL DEFAULT 'waiting',
                PRIMARY KEY (deadlineId, userId)
            )
            """
        )


create_table()


# Adds the username of whoever shared it
DEADLINES = """
    SELECT deadlines.*, (
        SELECT username FROM deadlines AS original JOIN users ON users.id = original.userId
        WHERE original.id = deadlines.originalId
    ) AS sharedBy
    FROM deadlines
"""


def to_deadline(row: sqlite3.Row) -> dict:
    names = ("id", "title", "dueDate", "dueTime", "notes", "sharedBy")
    return {**{name: row[name] for name in names}, "done": bool(row["done"])}


def get_my_deadline(db: sqlite3.Connection, deadline_id: str, user_id: str) -> sqlite3.Row:
    row = db.execute(
        f"{DEADLINES} WHERE id = ? AND userId = ?", (deadline_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Deadline not found")
    return row


# Cleans up after deadlines are deleted. Friends keep their copies
def tidy_deadlines(db: sqlite3.Connection):
    db.execute(
        """
        UPDATE deadlines SET originalId = NULL
        WHERE originalId IS NOT NULL AND originalId NOT IN (SELECT id FROM deadlines)
        """
    )
    db.execute("DELETE FROM deadlineShares WHERE deadlineId NOT IN (SELECT id FROM deadlines)")
    db.execute(
        """
        UPDATE deadlineShares SET answer = 'declined'
        WHERE answer = 'accepted' AND NOT EXISTS (
            SELECT 1 FROM deadlines
            WHERE originalId = deadlineShares.deadlineId
                AND deadlines.userId = deadlineShares.userId
        )
        """
    )


# No time means the end of the day
def load_deadlines(db: sqlite3.Connection, user_id: str) -> list[dict]:
    rows = db.execute(
        f"""
        {DEADLINES} WHERE userId = ?
        ORDER BY dueDate, COALESCE(dueTime, '24:00'), title
        """,
        (user_id,),
    ).fetchall()
    return [to_deadline(row) for row in rows]


def to_time_text(value: time | None) -> str | None:
    return value and value.isoformat(timespec="minutes")


@router.get("/api/deadlines")
def list_deadlines(user: CurrentUser):
    with closing(connect()) as db:
        return load_deadlines(db, user["id"])


@router.post("/api/deadlines", status_code=201)
def add_deadline(deadline: Deadline, user: CurrentUser):
    deadline_id = str(uuid4())
    with closing(connect()) as db, db:
        db.execute(
            """
            INSERT INTO deadlines (id, userId, title, dueDate, dueTime, notes, done)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                deadline_id,
                user["id"],
                deadline.title,
                deadline.dueDate.isoformat(),
                to_time_text(deadline.dueTime),
                deadline.notes or "",
                deadline.done or False,
            ),
        )
        return to_deadline(get_my_deadline(db, deadline_id, user["id"]))


@router.put("/api/deadlines/{deadline_id}")
def edit_deadline(deadline_id: str, deadline: Deadline, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # avoids races
        old = get_my_deadline(db, deadline_id, user["id"])
        details = (
            deadline.title,
            deadline.dueDate.isoformat(),
            to_time_text(deadline.dueTime),
            old["notes"] if deadline.notes is None else deadline.notes,
        )
        # Friends can only tick off their copy
        before = tuple(old[name] for name in ("title", "dueDate", "dueTime", "notes"))
        if old["originalId"] and details != before:
            raise HTTPException(
                status_code=403, detail=f"Only {old['sharedBy']} can change this deadline"
            )
        db.execute(
            """
            UPDATE deadlines SET title = ?, dueDate = ?, dueTime = ?, notes = ?
            WHERE id = ? OR originalId = ?
            """,
            (*details, deadline_id, deadline_id),
        )
        if deadline.done is not None:
            db.execute(
                "UPDATE deadlines SET done = ? WHERE id = ?", (deadline.done, deadline_id)
            )
        return to_deadline(get_my_deadline(db, deadline_id, user["id"]))


@router.delete("/api/deadlines/{deadline_id}", status_code=204)
def delete_deadline(deadline_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        deleted = db.execute(
            "DELETE FROM deadlines WHERE id = ? AND userId = ?", (deadline_id, user["id"])
        ).rowcount
        tidy_deadlines(db)
    if not deleted:
        raise HTTPException(status_code=404, detail="Deadline not found")
