import json
import time
from functools import lru_cache
from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Query

router = APIRouter()

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "student-calendar-hackathon-app/0.1"

search_lock = Lock()
last_search = 0.0


@lru_cache(maxsize=500)
def search_places(text: str) -> list[dict]:
    global last_search

    # The free service allows one search per second, so wait our turn.
    with search_lock:
        time.sleep(max(0, last_search + 1 - time.monotonic()))
        query = urlencode({"q": text, "format": "jsonv2", "limit": 5})
        request = Request(f"{SEARCH_URL}?{query}", headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=10) as response:
                results = json.load(response)
        finally:
            last_search = time.monotonic()

    return [
        {
            "name": result["display_name"],
            "lat": float(result["lat"]),
            "lng": float(result["lon"]),
        }
        for result in results
    ]


@router.get("/api/places")
def get_places(q: str = Query(min_length=3, max_length=200)):
    try:
        return search_places(" ".join(q.lower().split()))
    except (OSError, ValueError):
        raise HTTPException(status_code=502, detail="Place search isn't working right now")