import hmac
import sqlite3
from contextlib import closing

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

from accounts import (
    Code,
    CurrentUser,
    Email,
    NewPassword,
    Password,
    Username,
    cookie_rules,
    forget_login_tries,
    hash_password,
    save_password,
    use_login_try,
)
from codes import check_code, send_code
from database import connect
from invites import tidy_invites

router = APIRouter()


class ChangeUsername(BaseModel):
    username: Username


class ChangePassword(BaseModel):
    password: Password  # The one they have now.
    newPassword: NewPassword


class NewEmail(BaseModel):
    email: Email
    password: Password


class ChangeEmail(BaseModel):
    email: Email
    code: Code


class DeleteAccount(BaseModel):
    password: Password


# ---------- Helpers ----------

def check_password(user: dict, password: str):
    # Ask again before anything important, in case they left their account open somewhere.
    use_login_try(user["email"])
    with closing(connect()) as db, db:
        row = db.execute(
            "SELECT salt, passwordHash FROM users WHERE id = ?", (user["id"],)
        ).fetchone()
        if row is None or not hmac.compare_digest(
            hash_password(password, row["salt"]), row["passwordHash"]
        ):
            # Not 401, because they're still logged in.
            raise HTTPException(status_code=403, detail="That password is wrong")
        forget_login_tries(db, user["email"])


# ---------- Addresses the website can call ----------

@router.put("/api/me/username")
def change_username(change: ChangeUsername, user: CurrentUser):
    try:
        with closing(connect()) as db, db:
            db.execute(
                "UPDATE users SET username = ? WHERE id = ?", (change.username, user["id"])
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="That username is taken")
    return {**user, "username": change.username}


# This device stays logged in, and all their others are logged out.
@router.put("/api/me/password")
def change_password(change: ChangePassword, user: CurrentUser, response: Response):
    check_password(user, change.password)
    save_password(user["id"], change.newPassword, response)
    return user


# Changing your email takes two steps. This one sends a code to the new address.
@router.post("/api/me/email/send", status_code=204)
def send_email_code(new: NewEmail, user: CurrentUser):
    check_password(user, new.password)
    with closing(connect()) as db:
        owner = db.execute("SELECT id FROM users WHERE email = ?", (new.email,)).fetchone()
    if owner is not None:
        mine = owner["id"] == user["id"]
        raise HTTPException(
            status_code=409,
            detail="That's already your email" if mine else "That email already has an account",
        )
    send_code({**user, "email": new.email}, "change")


# This one changes it, if they have the code. Until then the old email still works.
@router.put("/api/me/email")
def change_email(change: ChangeEmail, user: CurrentUser):
    if not check_code(user["id"], change.email, "change", change.code):
        raise HTTPException(status_code=400, detail="That code is wrong or has run out")
    try:
        with closing(connect()) as db, db:
            db.execute(
                "UPDATE users SET email = ?, verified = 1 WHERE id = ?",
                (change.email, user["id"]),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="That email already has an account")
    return {**user, "email": change.email, "verified": True}


# Deletes everything about them for good.
@router.post("/api/me/delete", status_code=204)
def delete_account(request: DeleteAccount, user: CurrentUser, response: Response):
    check_password(user, request.password)
    with closing(connect()) as db, db:
        for table in (
            "events", "invites", "removedGuests", "votes", "meetStarts", "lifts",
            "deadlines", "calendarLinks",
            "sessions", "codes", "trips", "ways",
        ):
            db.execute(f"DELETE FROM {table} WHERE userId = ?", (user["id"],))
        db.execute("DELETE FROM friendships WHERE ? IN (fromId, toId)", (user["id"],))
        db.execute("DELETE FROM selectedFriends WHERE ? IN (userId, friendId)", (user["id"],))
        db.execute("DELETE FROM blocks WHERE ? IN (userId, blockedId)", (user["id"],))
        db.execute("DELETE FROM friendGroups WHERE userId = ?", (user["id"],))
        db.execute(
            """
            DELETE FROM groupMembers
            WHERE friendId = ? OR groupId NOT IN (SELECT id FROM friendGroups)
            """,
            (user["id"],),
        )
        db.execute("DELETE FROM users WHERE id = ?", (user["id"],))
        # Their events are gone, so take them out of the calendars of anyone who was going.
        tidy_invites(db)
    response.delete_cookie("session", **cookie_rules())
