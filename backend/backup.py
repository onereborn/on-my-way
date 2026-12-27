import hmac
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response

from database import connect
from settings import get_setting

router = APIRouter()


def copy_database() -> bytes:
    with TemporaryDirectory() as folder:
        file = Path(folder) / "copy.db"
        with closing(connect()) as db, closing(sqlite3.connect(file)) as copy:
            # Safe to run while the database is in use
            db.backup(copy)
            # Leave out logins, codes, what's needed to send notifications and saved directions
            for table in (
                "sessions", "codes", "loginTries",
                "notificationDevices", "sentNotifications", "pushKey", "savedAnswers",
            ):
                copy.execute(f"DELETE FROM {table}")
            copy.commit()
            copy.execute("VACUUM")  # Removes deleted rows from the file too
        return file.read_bytes()


# Off unless BACKUP_KEY is set
@router.get("/api/backup", include_in_schema=False)
def get_backup(key: Annotated[str, Header(alias="X-Backup-Key")] = ""):
    right_key = get_setting("BACKUP_KEY")
    if len(right_key) < 32:
        raise HTTPException(status_code=404, detail="Not Found")
    if not hmac.compare_digest(key.encode(), right_key.encode()):
        raise HTTPException(status_code=403, detail="That key is wrong")
    return Response(
        copy_database(),
        media_type="application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )
