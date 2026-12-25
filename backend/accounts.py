import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import closing
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator

from codes import check_code, send_code, send_code_later
from database import connect
from emojis import is_one_emoji
from routes import TravelMode
from settings import is_online

router = APIRouter()

THIRTY_DAYS = 60 * 60 * 24 * 30
LOGIN_TRIES = 10
LOGIN_WAIT = 60 * 15  # 15 minutes


# ---------- What you send to sign up or log in ----------

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
    ),
]


Username = Annotated[str, Field(pattern=r"^[A-Za-z0-9_]{3,20}$")]
NewPassword = Annotated[str, Field(min_length=8, max_length=128)]
Password = Annotated[str, Field(max_length=128)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{6}$")]


class NewAccount(BaseModel):
    email: Email
    username: Username
    password: NewPassword


class Login(BaseModel):
    email: Email
    password: Password


class VerifyEmail(BaseModel):
    code: Code


class Home(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Picture(BaseModel):
    emoji: str
    colour: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")  # Like #1d3fd8.

    @field_validator("emoji")
    @classmethod
    def check_emoji(cls, emoji: str) -> str:
        # Friends will see this, so it can't be used to write a message.
        if not is_one_emoji(emoji):
            raise ValueError("Pick one emoji")
        return emoji


class ChangeSettings(BaseModel):
    # Send only the ones that changed, so two devices don't undo each other.
    theme: str = Field(default="blue", pattern=r"^[a-z]{1,20}$")
    travel: TravelMode = "walk"
    alertMinutes: int = Field(default=10, ge=1, le=120)
    clock: Literal["12", "24"] = "12"
    distance: Literal["km", "miles"] = "km"
    weekStart: Literal["sunday", "monday"] = "sunday"


class ForgotPassword(BaseModel):
    email: Email


class ResetPassword(BaseModel):
    email: Email
    code: Code
    password: NewPassword


# ---------- Database ----------

def create_tables():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                salt BLOB NOT NULL,
                passwordHash BLOB NOT NULL,
                verified INTEGER NOT NULL DEFAULT 0,
                homeName TEXT,
                homeLat REAL,
                homeLng REAL,
                pictureEmoji TEXT,
                pictureColour TEXT,
                settings TEXT
            )
            """
        )
        # Older databases don't have these columns yet.
        columns = [row["name"] for row in db.execute("PRAGMA table_info(users)")]
        for column, kind in (
            ("verified", "INTEGER NOT NULL DEFAULT 0"),
            ("homeName", "TEXT"),
            ("homeLat", "REAL"),
            ("homeLng", "REAL"),
            ("pictureEmoji", "TEXT"),
            ("pictureColour", "TEXT"),
            ("settings", "TEXT"),  # Kept as JSON, like {"theme": "red"}.
        ):
            if column not in columns:
                db.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                tokenHash TEXT PRIMARY KEY,
                userId TEXT NOT NULL,
                expires INTEGER NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS loginTries (
                email TEXT PRIMARY KEY,
                tries INTEGER NOT NULL,
                lastTry INTEGER NOT NULL
            )
            """
        )


def to_picture(row: sqlite3.Row) -> dict | None:
    if row["pictureEmoji"] is None:
        return None  # They haven't picked one yet.
    return {"emoji": row["pictureEmoji"], "colour": row["pictureColour"]}


def to_user(row: sqlite3.Row) -> dict:
    # Never the password or salt. Only send this to the person it's about,
    # because it has their email and home address in it.
    home = None
    if row["homeName"] is not None:
        home = {"name": row["homeName"], "lat": row["homeLat"], "lng": row["homeLng"]}
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "verified": bool(row["verified"]),
        "home": home,
        "picture": to_picture(row),
        "settings": json.loads(row["settings"]) if row["settings"] else None,
    }


create_tables()


# ---------- Keeping passwords and logins safe ----------

def hash_password(password: str, salt: bytes) -> bytes:
    # Slow on purpose, so guessing lots of passwords takes far too long.
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def use_login_try(email: str):
    now = int(time.time())
    with closing(connect()) as db, db:
        # Forget old tries, so the count starts again after the wait.
        db.execute("DELETE FROM loginTries WHERE lastTry <= ?", (now - LOGIN_WAIT,))
        # Count it before checking the password, so lots of guesses at once don't get extra
        # tries. Emails with no account count too, so this doesn't give away who has one.
        allowed = db.execute(
            """
            INSERT INTO loginTries (email, tries, lastTry) VALUES (?, 1, ?)
            ON CONFLICT (email) DO UPDATE
            SET tries = loginTries.tries + 1, lastTry = excluded.lastTry
            WHERE loginTries.tries < ?
            """,
            (email, now, LOGIN_TRIES),
        ).rowcount
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many wrong guesses. Wait 15 minutes, or reset your password",
        )


def forget_login_tries(db: sqlite3.Connection, email: str):
    db.execute("DELETE FROM loginTries WHERE email = ?", (email,))


def cookie_rules() -> dict:
    # Online, the browser only sends the cookie over https, so nobody can read it on the way.
    return {"httponly": True, "samesite": "lax", "secure": is_online()}


def start_session(db: sqlite3.Connection, response: Response, user_id: str):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
    db.execute(
        "INSERT INTO sessions (tokenHash, userId, expires) VALUES (?, ?, ?)",
        (hash_token(token), user_id, now + THIRTY_DAYS),
    )
    response.set_cookie("session", token, max_age=THIRTY_DAYS, **cookie_rules())


def save_password(user_id: str, password: str, response: Response):
    salt = secrets.token_bytes(16)
    password_hash = hash_password(password, salt)
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE users SET salt = ?, passwordHash = ? WHERE id = ?",
            (salt, password_hash, user_id),
        )
        # Log out everywhere else, in case someone else knew the old password.
        db.execute("DELETE FROM sessions WHERE userId = ?", (user_id,))
        start_session(db, response, user_id)


SessionCookie = Annotated[str | None, Cookie()]


def current_user(session: SessionCookie = None) -> dict:
    with closing(connect()) as db:
        row = db.execute(
            """
            SELECT users.*
            FROM sessions JOIN users ON users.id = sessions.userId
            WHERE sessions.tokenHash = ? AND sessions.expires > ?
            """,
            (hash_token(session or ""), int(time.time())),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Log in first")
    return to_user(row)


# Add "user: CurrentUser" to an address to make it need a login.
CurrentUser = Annotated[dict, Depends(current_user)]


def maybe_user(session: SessionCookie = None) -> dict | None:
    try:
        return current_user(session)
    except HTTPException:
        return None


# For addresses that work without a login, but know more about you with one.
MaybeUser = Annotated[dict | None, Depends(maybe_user)]


# ---------- Addresses the website can call ----------

@router.post("/api/accounts", status_code=201)
def sign_up(account: NewAccount, response: Response, background: BackgroundTasks):
    user_id = str(uuid4())
    salt = secrets.token_bytes(16)
    password_hash = hash_password(account.password, salt)
    try:
        with closing(connect()) as db, db:
            db.execute(
                """
                INSERT INTO users (id, email, username, salt, passwordHash)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, account.email, account.username, salt, password_hash),
            )
            start_session(db, response, user_id)
    except sqlite3.IntegrityError as error:
        if "users.username" in str(error):
            raise HTTPException(status_code=409, detail="That username is taken")
        raise HTTPException(status_code=409, detail="That email already has an account")
    user = {
        "id": user_id,
        "username": account.username,
        "email": account.email,
        "verified": False,
        "home": None,
        "picture": None,
        "settings": None,
    }
    background.add_task(send_code_later, user, "verify")
    return user


@router.post("/api/login")
def log_in(login: Login, response: Response):
    use_login_try(login.email)
    with closing(connect()) as db, db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (login.email,)).fetchone()
        # Do the same work when there's no account, so the timing gives nothing away.
        password_hash = hash_password(login.password, user["salt"] if user else b"no account")
        if user is None or not hmac.compare_digest(password_hash, user["passwordHash"]):
            raise HTTPException(status_code=401, detail="Wrong email or password")
        forget_login_tries(db, login.email)
        start_session(db, response, user["id"])
    return to_user(user)


@router.post("/api/logout", status_code=204)
def log_out(response: Response, session: SessionCookie = None):
    with closing(connect()) as db, db:
        db.execute("DELETE FROM sessions WHERE tokenHash = ?", (hash_token(session or ""),))
    response.delete_cookie("session", **cookie_rules())


@router.get("/api/me")
def get_me(user: CurrentUser):
    return user


@router.put("/api/me/home")
def set_home(home: Home, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE users SET homeName = ?, homeLat = ?, homeLng = ? WHERE id = ?",
            (home.name, home.lat, home.lng, user["id"]),
        )
    return {**user, "home": home}


@router.delete("/api/me/home", status_code=204)
def remove_home(user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE users SET homeName = NULL, homeLat = NULL, homeLng = NULL WHERE id = ?",
            (user["id"],),
        )


@router.put("/api/me/picture")
def set_picture(picture: Picture, user: CurrentUser):
    with closing(connect()) as db, db:
        db.execute(
            "UPDATE users SET pictureEmoji = ?, pictureColour = ? WHERE id = ?",
            (picture.emoji, picture.colour, user["id"]),
        )
    return {**user, "picture": picture}


@router.patch("/api/me/settings")
def change_settings(change: ChangeSettings, user: CurrentUser):
    changed = change.model_dump(exclude_unset=True)
    with closing(connect()) as db, db:
        # json_patch adds these to the ones already saved, and leaves the rest alone.
        db.execute(
            "UPDATE users SET settings = json_patch(COALESCE(settings, '{}'), ?) WHERE id = ?",
            (json.dumps(changed), user["id"]),
        )
        row = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return to_user(row)


@router.post("/api/verify")
def verify_email(request: VerifyEmail, user: CurrentUser):
    if not check_code(user["id"], user["email"], "verify", request.code):
        raise HTTPException(status_code=400, detail="That code is wrong or has run out")
    with closing(connect()) as db, db:
        db.execute("UPDATE users SET verified = 1 WHERE id = ?", (user["id"],))
    return {**user, "verified": True}


@router.post("/api/verify/send", status_code=204)
def send_verify_code(user: CurrentUser):
    if user["verified"]:
        raise HTTPException(status_code=409, detail="Your email is already verified")
    send_code(user, "verify")


def send_reset_code(email: str):
    with closing(connect()) as db:
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if row is not None:
        send_code_later(to_user(row), "reset")


@router.post("/api/password/forgot", status_code=204)
def forgot_password(request: ForgotPassword, background: BackgroundTasks):
    # Always gives the same answer, so nobody can use it to find out who has an account.
    background.add_task(send_reset_code, request.email)


@router.post("/api/password/reset")
def reset_password(request: ResetPassword, response: Response):
    with closing(connect()) as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (request.email,)).fetchone()
    user_id = user["id"] if user else "nobody"
    if not check_code(user_id, request.email, "reset", request.code):
        raise HTTPException(status_code=400, detail="That code is wrong or has run out")

    save_password(user_id, request.password, response)
    with closing(connect()) as db, db:
        # Getting the code proves the email is theirs, so it counts as verified too.
        db.execute("UPDATE users SET verified = 1 WHERE id = ?", (user_id,))
        forget_login_tries(db, request.email)
    return {**to_user(user), "verified": True}
