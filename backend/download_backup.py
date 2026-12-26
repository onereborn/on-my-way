# Saves a copy of the live database in backend/backups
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
USER_AGENT = "OnMyWay backup"  # Python's usual one is blocked by Cloudflare
FOLDER = Path(__file__).parent / "backups"


def make_key():
    # New line first, in case the file doesn't end with one
    with SETTINGS_FILE.open("a", encoding="utf-8") as file:
        file.write(f"\nBACKUP_KEY={secrets.token_urlsafe(32)}\n")


def download(key: str) -> bytes:
    address = get_setting("BACKUP_FROM") or LIVE_BACKEND  # BACKUP_FROM is for testing
    headers = {"X-Backup-Key": key, "User-Agent": USER_AGENT}
    request = Request(f"{address}/api/backup", headers=headers)
    try:
        with urlopen(request, timeout=60) as response:
            return response.read()
    except HTTPError as error:
        if error.code == 404:
            sys.exit("The live back end doesn't have BACKUP_KEY yet.")
        if error.code == 403 and b"That key is wrong" in error.read():
            sys.exit("The live back end has a different BACKUP_KEY.")
        sys.exit(f"The live back end had a problem ({error.code}).")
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
        sys.exit("The download was damaged, so it wasn't kept.")
    print(f"Saved {users} accounts and {events} events in {file}")


if __name__ == "__main__":
    key = get_setting("BACKUP_KEY")
    if key:
        save(download(key))
    else:
        make_key()
