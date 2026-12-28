# Shows who's been reported on the live website, and suspends accounts
#   see_reports.py
#   see_reports.py suspend username
#   see_reports.py unsuspend username
import json
import sys
from datetime import datetime
from urllib.parse import quote

from live import ask_live
from settings import get_setting

REASONS = {
    "spam": "Spam",
    "bullying": "Bullying or harassment",
    "inappropriate": "Something inappropriate",
    "pretending": "Pretending to be someone else",
    "other": "Something else",
}


# People can type anything, including codes that change what the terminal shows
def clean(text: str) -> str:
    return "".join(letter if letter.isprintable() or letter == "\n" else "?" for letter in text)


def show(report: dict):
    name = report["username"] or f"{report['reportedAs']} (no account)"
    if report["username"] and report["username"].lower() != report["reportedAs"].lower():
        name += f" (was {report['reportedAs']})"
    if report["suspended"]:
        name += ", suspended"
    sender = report["sender"] or "someone who's left"
    print(f"{datetime.fromtimestamp(report['sentAt']):%d %b %Y %H:%M}  {name}")
    print(f"    {REASONS.get(report['reason'], report['reason'])}, from {sender}")
    for line in clean(report["details"]).splitlines():
        print(f"    | {line}")
    print()


def show_all(key: str):
    answer = json.loads(ask_live("/api/reports", key))
    for report in answer["reports"]:
        show(report)
    suspended = ", ".join(answer["suspended"]) or "nobody"
    print(f"Reports: {len(answer['reports'])}. Suspended: {suspended}")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    key = get_setting("BACKUP_KEY")
    if not key:
        sys.exit("There's no BACKUP_KEY in .env.local yet.")
    match sys.argv[1:]:
        case []:
            show_all(key)
        case ["suspend", username]:
            ask_live(f"/api/suspended/{quote(username, safe='')}", key, "PUT")
            print(f"{username} is suspended, and can't log in any more.")
        case ["unsuspend", username]:
            ask_live(f"/api/suspended/{quote(username, safe='')}", key, "DELETE")
            print(f"{username} can log in again.")
        case _:
            sys.exit("Use it with nothing after it, or: suspend username, or: unsuspend username")
