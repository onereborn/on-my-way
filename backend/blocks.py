# Blocking someone. To them, it looks like you don't have an account, and nothing tells them why.
from contextlib import closing

from fastapi import APIRouter, HTTPException

from accounts import CurrentUser
from database import connect
from friends import cut_ties, find_person, to_person

router = APIRouter()


# Everyone you've blocked. The status is always "none", as blocking ends a friendship.
@router.get("/api/blocks")
def list_blocked(user: CurrentUser):
    with closing(connect()) as db:
        rows = db.execute(
            """
            SELECT users.* FROM blocks JOIN users ON users.id = blocks.blockedId
            WHERE blocks.userId = ?
            ORDER BY users.username
            """,
            (user["id"],),
        ).fetchall()
    return [to_person(row, "none") for row in rows]


@router.put("/api/blocks/{username}", status_code=204)
def block_person(username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # So a request or invite can't slip in halfway through.
        person = find_person(db, username, user["id"])
        if person["id"] == user["id"]:
            raise HTTPException(status_code=400, detail="You can't block yourself")
        db.execute(
            "INSERT OR IGNORE INTO blocks (userId, blockedId) VALUES (?, ?)",
            (user["id"], person["id"]),
        )
        cut_ties(db, user["id"], person["id"])


# This doesn't make them friends again. They'd have to ask.
@router.delete("/api/blocks/{username}", status_code=204)
def unblock_person(username: str, user: CurrentUser):
    with closing(connect()) as db, db:
        removed = db.execute(
            """
            DELETE FROM blocks
            WHERE userId = ? AND blockedId = (SELECT id FROM users WHERE username = ?)
            """,
            (user["id"], username),
        ).rowcount
    if not removed:
        raise HTTPException(status_code=404, detail="You haven't blocked them")
