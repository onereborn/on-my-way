# Saves a copy of the live database in backend/backups on your PC. Git ignores that folder.
# Run it from the project folder:  backend\.venv\Scripts\python.exe backend\download_backup.py
import secrets
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from settings import SETTINGS_FILE, get_setting

LIVE_BACKEND = "https://on-my-way.deployxa.online"
FOLDER = Path(__file__).parent / "backups"


def make_key():
    # Only ever adds to the file. It starts a new line, in case the last one isn't finished.
    with SETTINGS_FILE.open("a", encoding="utf-8") as file:
        file.write(f"\nBACKUP_KEY={secrets.token_urlsafe(32)}\n")
    print("Made a secret key and saved it as BACKUP_KEY in .env.local.")
    print("Now add BACKUP_KEY to the back end's variables on Deployxa, with the same value.")
    print("Then redeploy the back end and run this again.")


def download(key: str) -> bytes:
    address = get_setting("BACKUP_FROM") or LIVE_BACKEND  # BACKUP_FROM is only for testing.
    request = Request(f"{address}/api/backup", headers={"X-Backup-Key": key})
    try:
        with urlopen(request, timeout=60) as response:
            return response.read()
    except HTTPError as error:
        if error.code == 404:
            sys.exit("The live back end doesn't have BACKUP_KEY yet. Add it, then redeploy.")
        if error.code == 403:
            sys.exit("The key in .env.local isn't the same as the one on Deployxa.")
        sys.exit(f"The live back end had a problem ({error.code}). Try again in a minute.")
    except OSError as error:
        sys.exit(f"Couldn't reach the live back end: {error}")


def save(data: bytes):
    FOLDER.mkdir(exist_ok=True)
    file = FOLDER / f"onmyway-{datetime.now():%Y-%m-%d-%H%M%S}.db"
    file.write_bytes(data)
    try:
        with closing(sqlite3.connect(file)) as db:
            healthy = db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            users = db.execute("SELECT count(*) FROM users").fetchone()[0]
            events = db.execute("SELECT count(*) FROM events").fetchone()[0]
    except sqlite3.Error:
        healthy = False
    if not healthy:
        file.unlink()
        sys.exit("The download was damaged, so it wasn't kept. Try again.")
    print(f"Saved {users} accounts and {events} events in {file}")
    print("It has people's emails in it, so don't share it or put it online.")


if __name__ == "__main__":
    key = get_setting("BACKUP_KEY")
    if key:
        save(download(key))
    else:
        make_key()
