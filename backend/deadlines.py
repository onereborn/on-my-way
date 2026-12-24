# Things with a due date and nowhere to go, like homework. Only you can see yours.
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
    dueDate: date  # Like 2027-01-14.
    dueTime: time | None = None  # Like 09:00. Leave it out for any time that day.
    # Leave these out to keep a deadline as it was.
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


# ---------- Database ----------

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
                done INTEGER NOT NULL DEFAULT 0
            )
            """
        )


create_table()


# ---------- Helpers ----------

def to_deadline(row: sqlite3.Row) -> dict:
    names = ("id", "title", "dueDate", "dueTime", "notes")
    return {**{name: row[name] for name in names}, "done": bool(row["done"])}


# The next one due comes first. One with no time is due by the end of that day.
def load_deadlines(db: sqlite3.Connection, user_id: str) -> list[dict]:
    rows = db.execute(
        """
        SELECT * FROM deadlines WHERE userId = ?
        ORDER BY dueDate, COALESCE(dueTime, '24:00'), title
        """,
        (user_id,),
    ).fetchall()
    return [to_deadline(row) for row in rows]


def to_time_text(value: time | None) -> str | None:
    return value and value.isoformat(timespec="minutes")


# ---------- Addresses the website can call ----------

@router.get("/api/deadlines")
def list_deadlines(user: CurrentUser):
    with closing(connect()) as db:
        return load_deadlines(db, user["id"])


@router.post("/api/deadlines", status_code=201)
def add_deadline(deadline: Deadline, user: CurrentUser):
    with closing(connect()) as db, db:
        row = db.execute(
            """
            INSERT INTO deadlines (id, userId, title, dueDate, dueTime, notes, done)
            VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *
            """,
            (
                str(uuid4()),
                user["id"],
                deadline.title,
                deadline.dueDate.isoformat(),
                to_time_text(deadline.dueTime),
                deadline.notes or "",
                deadline.done or False,
            ),
        ).fetchone()
        return to_deadline(row)


@router.put("/api/deadlines/{deadline_id}")
def edit_deadline(deadline_id: str, deadline: Deadline, user: CurrentUser):
    with closing(connect()) as db, db:
        row = db.execute(
            """
            UPDATE deadlines SET title = ?, dueDate = ?, dueTime = ?,
                notes = COALESCE(?, notes), done = COALESCE(?, done)
            WHERE id = ? AND userId = ? RETURNING *
            """,
            (
                deadline.title,
                deadline.dueDate.isoformat(),
                to_time_text(deadline.dueTime),
                deadline.notes,
                deadline.done,
                deadline_id,
                user["id"],
            ),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Deadline not found")
        return to_deadline(row)


@router.delete("/api/deadlines/{deadline_id}", status_code=204)
def delete_deadline(deadline_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        deleted = db.execute(
            "DELETE FROM deadlines WHERE id = ? AND userId = ?", (deadline_id, user["id"])
        ).rowcount
    if not deleted:
        raise HTTPException(status_code=404, detail="Deadline not found")
