# Lets everyone invited vote on when or where an event should be. The host has the final say.
import sqlite3
from contextlib import closing
from datetime import datetime
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, NaiveDatetime, StringConstraints, model_validator

from accounts import CurrentUser
from database import connect
from friends import get_status, to_person
from invites import change_event, check_host, find_shared_event

router = APIRouter()


# A time, a place or both. Anything left out stays as it is on the event.
class Option(BaseModel):
    start: NaiveDatetime | None = None
    end: NaiveDatetime | None = None  # Leave it out to keep the event as long as it is now.
    place: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_option(self):
        if self.start is None and self.place is None:
            raise ValueError("Every option needs a time or a place")
        if self.start is not None and not 2000 <= self.start.year < 2100:
            raise ValueError("Check the year")
        if self.end is not None and (self.start is None or self.end <= self.start):
            raise ValueError("The event has to end after it starts")
        if (self.lat is None) != (self.lng is None):
            raise ValueError("send both lat and lng, or neither")
        if self.lat is not None and self.place is None:
            raise ValueError("A spot on the map needs a name")
        return self


class StartVote(BaseModel):
    options: list[Option] = Field(min_length=2, max_length=10)


class MyVotes(BaseModel):
    options: list[str] = Field(max_length=10)  # The ids of every option that works for them.


class PickOption(BaseModel):
    option: str


# ---------- Helpers ----------

def to_text(time: datetime | None) -> str | None:
    return time and time.isoformat(timespec="minutes")


def list_options(db: sqlite3.Connection, event_id: str) -> list[sqlite3.Row]:
    return db.execute(
        "SELECT * FROM voteOptions WHERE eventId = ? ORDER BY position", (event_id,)
    ).fetchall()


def delete_vote(db: sqlite3.Connection, event_id: str) -> bool:
    options = "(SELECT id FROM voteOptions WHERE eventId = ?)"
    db.execute(f"DELETE FROM votes WHERE optionId IN {options}", (event_id,))
    deleted = db.execute("DELETE FROM voteOptions WHERE eventId = ?", (event_id,)).rowcount
    return deleted > 0


def to_vote(db: sqlite3.Connection, event_id: str, user_id: str) -> dict:
    # Someone who's been taken off the guest list doesn't count any more.
    rows = db.execute(
        """
        SELECT votes.optionId, users.*, EXISTS (
            SELECT 1 FROM blocks WHERE blocks.userId = users.id AND blockedId = :me
        ) AS hidden
        FROM votes
        JOIN voteOptions ON voteOptions.id = votes.optionId
        JOIN users ON users.id = votes.userId
        WHERE voteOptions.eventId = :event AND (
            EXISTS (SELECT 1 FROM events WHERE id = :event AND userId = users.id)
            OR EXISTS (SELECT 1 FROM invites WHERE eventId = :event AND userId = users.id)
        )
        ORDER BY users.username
        """,
        {"event": event_id, "me": user_id},
    ).fetchall()

    options = []
    for option in list_options(db, event_id):
        voters = [row for row in rows if row["optionId"] == option["id"]]
        names = ("id", "start", "end", "place", "lat", "lng")
        options.append(
            {
                **{name: option[name] for name in names if option[name] is not None},
                "votes": len(voters),
                "mine": user_id in [voter["id"] for voter in voters],
                # Leaves out anyone who's blocked the person looking.
                "voters": [
                    to_person(voter, get_status(db, user_id, voter["id"]))
                    for voter in voters
                    if not voter["hidden"]
                ],
            }
        )
    return {"options": options}


# ---------- Addresses the website can call ----------

# The options are empty when there's no vote.
@router.get("/api/events/{event_id}/vote")
def get_vote(event_id: str, user: CurrentUser):
    with closing(connect()) as db:
        return to_vote(db, find_shared_event(db, event_id, user["id"]), user["id"])


# Starts a vote. If there's one already, this replaces it and everyone votes again.
@router.put("/api/events/{event_id}/vote")
def start_vote(event_id: str, vote: StartVote, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So starting two at once doesn't mix them together.
        check_host(db, event_id, user["id"])
        delete_vote(db, event_id)
        for position, option in enumerate(vote.options):
            db.execute(
                "INSERT INTO voteOptions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid4()),
                    event_id,
                    position,
                    to_text(option.start),
                    to_text(option.end),
                    option.place,
                    option.lat,
                    option.lng,
                ),
            )
        return to_vote(db, event_id, user["id"])


@router.delete("/api/events/{event_id}/vote", status_code=204)
def stop_vote(event_id: str, user: CurrentUser):
    with closing(connect()) as db, db:
        check_host(db, event_id, user["id"])
        if not delete_vote(db, event_id):
            raise HTTPException(status_code=404, detail="There's no vote to stop")


# Everyone invited can vote, even before they've answered the invite. Send an empty list to take
# your votes back.
@router.put("/api/events/{event_id}/vote/mine")
def set_my_votes(event_id: str, mine: MyVotes, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So the options can't change halfway through.
        shared_id = find_shared_event(db, event_id, user["id"])
        options = {option["id"] for option in list_options(db, shared_id)}
        if not options.issuperset(mine.options):
            raise HTTPException(status_code=409, detail="The vote has changed, so look again")
        db.executemany(
            "DELETE FROM votes WHERE optionId = ? AND userId = ?",
            [(option, user["id"]) for option in options],
        )
        db.executemany(
            "INSERT INTO votes (optionId, userId) VALUES (?, ?)",
            [(option, user["id"]) for option in set(mine.options)],
        )
        return to_vote(db, shared_id, user["id"])


# Changes the event to one of the options, for everyone going, and ends the vote.
@router.post("/api/events/{event_id}/vote/pick", status_code=204)
def pick_option(event_id: str, pick: PickOption, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        check_host(db, event_id, user["id"])
        option = next((row for row in list_options(db, event_id) if row["id"] == pick.option), None)
        if option is None:
            raise HTTPException(status_code=409, detail="The vote has changed, so look again")

        changes = {}
        if option["start"] is not None:
            event = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            end = option["end"]
            if end is None and event["end"] is not None:
                old_start = datetime.fromisoformat(event["start"])
                length = datetime.fromisoformat(event["end"]) - old_start
                end = to_text(datetime.fromisoformat(option["start"]) + length)
            changes |= {"start": option["start"], "end": end}
        if option["place"] is not None:
            changes |= {name: option[name] for name in ("place", "lat", "lng")}
        change_event(db, event_id, changes)
        delete_vote(db, event_id)
