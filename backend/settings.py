import os
from pathlib import Path

# Not in Git
SETTINGS_FILE = Path(__file__).parent.parent / ".env.local"


def get_setting(name: str) -> str:
    if name in os.environ:
        return os.environ[name].strip()

    found = ""
    if SETTINGS_FILE.exists():
        for line in SETTINGS_FILE.read_text(encoding="utf-8-sig").splitlines():
            key, equals, value = line.partition("=")
            if equals and key.strip() == name:
                found = value.strip().strip('"')
    return found


def is_online() -> bool:
    # ONLINE=yes on the host
    return get_setting("ONLINE").lower() in ("yes", "true", "1")
