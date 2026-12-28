# Lets the scripts in this folder talk to the live back end
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from settings import get_setting

LIVE_BACKEND = "https://on-my-way.deployxa.online"
USER_AGENT = "OnMyWay backup"  # Python's usual one is blocked by Cloudflare


def get_problem(error: HTTPError) -> str | None:
    try:
        return json.loads(error.read())["detail"]
    except (ValueError, KeyError, TypeError):
        return None  # Not from our back end


def ask_live(path: str, key: str, method: str = "GET") -> bytes:
    address = get_setting("BACKUP_FROM") or LIVE_BACKEND  # BACKUP_FROM is for testing
    headers = {"X-Backup-Key": key, "User-Agent": USER_AGENT}
    request = Request(f"{address}{path}", headers=headers, method=method)
    try:
        with urlopen(request, timeout=60) as response:
            return response.read()
    except HTTPError as error:
        problem = get_problem(error)
        if error.code == 404 and problem == "Nobody has that username":
            sys.exit("Nobody has that username.")
        if error.code == 404:
            sys.exit("The live back end is out of date, or doesn't have BACKUP_KEY yet.")
        if error.code == 403 and problem == "That key is wrong":
            sys.exit("The live back end has a different BACKUP_KEY.")
        sys.exit(f"The live back end had a problem ({error.code}).")
    except OSError as error:
        sys.exit(f"Couldn't reach the live back end: {error}")
