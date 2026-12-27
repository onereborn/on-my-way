# Remembers answers from other websites, so they're only asked the same thing once a month
import json
import sqlite3
import time
import zlib
from contextlib import closing
from functools import wraps
from itertools import count
from threading import BoundedSemaphore, Lock

from database import connect

DAY = 24 * 60 * 60  # Seconds
KEEP_FOR = 30 * DAY
KEEP_EMPTY_FOR = DAY  # It might get added to the map
FORGET_AFTER = 60 * DAY  # Until then, old ones are used if the website isn't working
MOST_BYTES = 50_000_000
MOST_RECENT = 1000
MOST_WAITING = 15
VERSION = 1  # Goes up if the answers change shape

recent = {}  # question: (time saved, answer). Lost when the back end restarts
recent_lock = Lock()
saves = count()


class TooBusy(OSError):
    pass


# These websites only allow one question a second, and a long queue would hold up everyone else
class ShortQueue:
    def __init__(self):
        self.places = BoundedSemaphore(MOST_WAITING)

    def __enter__(self):
        if not self.places.acquire(blocking=False):
            raise TooBusy("Too many people are waiting")

    def __exit__(self, *error):
        self.places.release()


def create_table():
    with closing(connect()) as db, db:
        # Not linked to anyone
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS savedAnswers (
                question TEXT PRIMARY KEY,
                savedAt INTEGER NOT NULL,
                answer BLOB NOT NULL
            )
            """
        )


create_table()


# (answer, whether it's still fresh)
def load(question: str) -> tuple[list, bool] | None:
    with recent_lock:
        found = recent.get(question)
    if found is None:
        with closing(connect()) as db:
            found = db.execute(
                "SELECT savedAt, answer FROM savedAnswers WHERE question = ?", (question,)
            ).fetchone()
    if found is None:
        return None
    saved_at, packed = found
    answer = json.loads(zlib.decompress(packed))
    return answer, time.time() - saved_at < (KEEP_FOR if answer else KEEP_EMPTY_FOR)


def tidy(db: sqlite3.Connection):
    db.execute("DELETE FROM savedAnswers WHERE savedAt < ?", (int(time.time()) - FORGET_AFTER,))
    # Oldest first
    db.execute(
        """
        DELETE FROM savedAnswers WHERE question IN (
            SELECT question FROM (
                SELECT question, sum(length(answer)) OVER (ORDER BY savedAt DESC, question) AS total
                FROM savedAnswers
            ) WHERE total > ?
        )
        """,
        (MOST_BYTES,),
    )


def save(question: str, answer: list, for_good: bool):
    now, packed = int(time.time()), zlib.compress(json.dumps(answer).encode())
    with recent_lock:
        recent.pop(question, None)
        recent[question] = (now, packed)
        while len(recent) > MOST_RECENT:
            del recent[next(iter(recent))]
    if not for_good:
        return
    try:
        with closing(connect()) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO savedAnswers VALUES (?, ?, ?)", (question, now, packed)
            )
            if next(saves) % 100 == 0:
                tidy(db)
    except sqlite3.Error as error:
        print(f"Answer not saved: {error}", flush=True)  # They still get their answer


# For functions that return lists. can_save gets the same details, and says if the answer
# can go in the database
def remember(can_save=lambda *details: True):
    def wrap(find):
        locks = [Lock() for _ in range(64)]

        @wraps(find)
        def find_saved(*details):
            question = json.dumps([VERSION, find.__name__, *details], ensure_ascii=False)
            found = load(question)
            if found and found[1]:
                return found[0]
            # If a few people ask the same thing at once, only the first one asks the website
            with locks[hash(question) % len(locks)]:
                found = load(question)
                if found and found[1]:
                    return found[0]
                try:
                    answer = find(*details)
                except Exception:
                    if found:
                        return found[0]
                    raise
                save(question, answer, can_save(*details))
                return answer

        return find_saved

    return wrap


# spot is the text used in questions, like "-0.12345,51.12345"
def forget_spot(db: sqlite3.Connection, spot: str):
    db.execute("DELETE FROM savedAnswers WHERE instr(question, ?)", (spot,))
    with recent_lock:
        for question in [question for question in recent if spot in question]:
            del recent[question]
