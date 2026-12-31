# News for people's phones, kept until alert_timer.py sends it
import sqlite3
import time
from contextlib import closing

from database import connect


def create_table():
    with closing(connect()) as db, db:
        # kind is invites, friendRequests or changes, and aboutId is the host's event or the person
        # asking. The rest is how the event was before, for changes
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS news (
                userId TEXT NOT NULL,
                kind TEXT NOT NULL,
                aboutId TEXT NOT NULL,
                title TEXT,
                place TEXT,
                start TEXT,
                "end" TEXT,
                skipped INTEGER,
                addedAt INTEGER NOT NULL,
                PRIMARY KEY (userId, kind, aboutId)
            )
            """
        )


create_table()


# Only kept for people who want to know
def add_news(db: sqlite3.Connection, kind: str, pairs: list[tuple[str, str]]):
    db.executemany(
        f"""
        INSERT OR IGNORE INTO news (userId, kind, aboutId, addedAt)
        SELECT ?1, ?2, ?3, ?4
        WHERE EXISTS (SELECT 1 FROM notificationDevices WHERE userId = ?1 AND {kind})
        """,
        [(user_id, kind, about_id, int(time.time())) for user_id, about_id in pairs],
    )


# Runs before guests' copies change, so they can be told what's different.
# which picks the copies
def add_changes(db: sqlite3.Connection, which: str, values: dict):
    db.execute(
        f"""
        INSERT INTO news (userId, kind, aboutId, title, place, start, "end", skipped, addedAt)
        SELECT userId, 'changes', hostEventId, title, place, start, "end", skipped, :addedAt
        FROM events
        WHERE hostEventId IS NOT NULL AND {which}
            AND userId IN (SELECT userId FROM notificationDevices WHERE changes)
        ON CONFLICT DO UPDATE SET addedAt = excluded.addedAt
        """,
        {**values, "addedAt": int(time.time())},
    )
