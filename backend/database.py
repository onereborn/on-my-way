import sqlite3
from pathlib import Path

from settings import get_setting

# Next to this file on your PC. A hosting site replaces that folder with every
# update, so DATA_FOLDER tells it to use one that is kept.
FOLDER = Path(get_setting("DATA_FOLDER") or Path(__file__).parent)
FOLDER.mkdir(parents=True, exist_ok=True)
DATABASE = FOLDER / "onmyway.db"


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db
