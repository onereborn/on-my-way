import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, Depends, Response

from database import connect
from owner import check_key

router = APIRouter()


def copy_database() -> bytes:
    with TemporaryDirectory() as folder:
        file = Path(folder) / "copy.db"
        with closing(connect()) as db, closing(sqlite3.connect(file)) as copy:
            # Safe to run while the database is in use
            db.backup(copy)
            # Leave out logins, codes, saved directions, and anything to do with notifications
            for table in (
                "sessions", "codes", "loginTries",
                "notificationDevices", "sentNotifications", "pushKey", "news",
                "savedAnswers",
            ):
                copy.execute(f"DELETE FROM {table}")
            copy.commit()
            copy.execute("VACUUM")  # Removes deleted rows from the file too
        return file.read_bytes()


@router.get("/api/backup", include_in_schema=False, dependencies=[Depends(check_key)])
def get_backup():
    return Response(
        copy_database(),
        media_type="application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )
