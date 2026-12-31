# Checks every few seconds whether there's a notification to send
import time
from contextlib import asynccontextmanager, closing
from threading import Event, Thread
from uuid import uuid4

from alerts import log
from database import connect
from deadline_alerts import send_deadlines
from leave_alerts import check_everyone
from news_alerts import send_news

CHECK_EVERY = 20  # Seconds
OWNER_GONE = 120  # Seconds

THIS_COPY = str(uuid4())


def create_table():
    with closing(connect()) as db, db:
        # Which running copy of the back end sends them
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS alertOwner (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                copy TEXT NOT NULL,
                seenAt INTEGER NOT NULL
            )
            """
        )


create_table()


def take_over():
    with closing(connect()) as db, db:
        db.execute(
            "INSERT OR REPLACE INTO alertOwner VALUES (1, ?, ?)", (THIS_COPY, int(time.time()))
        )


# The host keeps the last version running for a while, so only the newest copy sends.
# An older one carries on if the newest stops
def is_my_turn() -> bool:
    now = int(time.time())
    with closing(connect()) as db, db:
        return db.execute(
            "UPDATE alertOwner SET copy = ?1, seenAt = ?2 WHERE copy = ?1 OR seenAt < ?3",
            (THIS_COPY, now, now - OWNER_GONE),
        ).rowcount == 1


def keep_checking(stop: Event):
    while not stop.wait(CHECK_EVERY):
        for check in (check_everyone, send_news, send_deadlines):
            try:
                if is_my_turn():
                    check()
            except Exception:
                log.exception("Couldn't check what to send")


@asynccontextmanager
async def run_alerts(app):
    take_over()
    stop = Event()
    Thread(target=keep_checking, args=(stop,), daemon=True).start()
    yield
    stop.set()
