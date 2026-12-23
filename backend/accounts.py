import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import closing
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints

from database import connect

router = APIRouter()

THIRTY_DAYS = 60 * 60 * 24 * 30


# ---------- What you send to sign up or log in ----------

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]


class NewAccount(BaseModel):
    email: Email
    username: str = Field(pattern=r"^[A-Za-z0-9_]{3,20}$")
    password: str = Field(min_length=8, max_length=128)


class Login(BaseModel):
    email: Email
    password: str = Field(max_length=128)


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
                passwordHash BLOB NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                tokenHash TEXT PRIMARY KEY,
                userId TEXT NOT NULL,
                expires INTEGER NOT NULL
            )
            """
        )


create_tables()


# ---------- Keeping passwords and logins safe ----------

def hash_password(password: str, salt: bytes) -> bytes:
    # Slow on purpose, so guessing lots of passwords takes far too long.
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: sqlite3.Connection, response: Response, user_id: str):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE expires <= ?", (now,))
    db.execute(
        "INSERT INTO sessions (tokenHash, userId, expires) VALUES (?, ?, ?)",
        (hash_token(token), user_id, now + THIRTY_DAYS),
    )
    # Add secure=True here when the app goes online with https.
    response.set_cookie("session", token, max_age=THIRTY_DAYS, httponly=True, samesite="lax")


SessionCookie = Annotated[str | None, Cookie()]


def current_user(session: SessionCookie = None) -> dict:
    with closing(connect()) as db:
        row = db.execute(
            """
            SELECT users.id, users.username, users.email
            FROM sessions JOIN users ON users.id = sessions.userId
            WHERE sessions.tokenHash = ? AND sessions.expires > ?
            """,
            (hash_token(session or ""), int(time.time())),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Log in first")
    return dict(row)


# Add "user: CurrentUser" to an address to make it need a login.
CurrentUser = Annotated[dict, Depends(current_user)]


# ---------- Addresses the website can call ----------

@router.post("/api/accounts", status_code=201)
def sign_up(account: NewAccount, response: Response):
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
    return {"id": user_id, "username": account.username, "email": account.email}


@router.post("/api/login")
def log_in(login: Login, response: Response):
    with closing(connect()) as db, db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (login.email,)).fetchone()
        # Do the same work when there's no account, so the timing gives nothing away.
        password_hash = hash_password(login.password, user["salt"] if user else b"no account")
        if user is None or not hmac.compare_digest(password_hash, user["passwordHash"]):
            raise HTTPException(status_code=401, detail="Wrong email or password")
        start_session(db, response, user["id"])
    return {"id": user["id"], "username": user["username"], "email": user["email"]}


@router.post("/api/logout", status_code=204)
def log_out(response: Response, session: SessionCookie = None):
    with closing(connect()) as db, db:
        db.execute("DELETE FROM sessions WHERE tokenHash = ?", (hash_token(session or ""),))
    response.delete_cookie("session", httponly=True, samesite="lax")


@router.get("/api/me")
def get_me(user: CurrentUser):
    return user
