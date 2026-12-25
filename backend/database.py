import sqlite3
from pathlib import Path

from settings import get_setting


def find_database() -> Path:
    # DATA_FOLDER wins over DATABASE_URL
    folder = get_setting("DATA_FOLDER")
    if folder:
        return Path(folder) / "onmyway.db"

    # The host wipes this folder on updates, so use its storage path
    kind, _, address = get_setting("DATABASE_URL").partition(":")
    place = address.partition("?")[0]
    if kind in ("file", "sqlite") and place.strip("/"):
        if place.startswith("/"):
            place = "/" + place.lstrip("/")
        return Path(place)

    return Path(__file__).parent / "onmyway.db"


DATABASE = find_database()
DATABASE.parent.mkdir(parents=True, exist_ok=True)


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db
