import sqlite3
from pathlib import Path

DATABASE = Path(__file__).with_name("onmyway.db")


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db
