# For whoever runs OnMyWay. Uses the same key as backups
import hmac
from typing import Annotated

from fastapi import Header, HTTPException

from settings import get_setting


# Off unless BACKUP_KEY is set
def check_key(key: Annotated[str, Header(alias="X-Backup-Key")] = ""):
    right_key = get_setting("BACKUP_KEY")
    if len(right_key) < 32:
        raise HTTPException(status_code=404, detail="Not Found")
    if not hmac.compare_digest(key.encode(), right_key.encode()):
        raise HTTPException(status_code=403, detail="That key is wrong")
