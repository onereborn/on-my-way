import json
import math
import time
from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Query

from saved_answers import ShortQueue, TooBusy, remember

router = APIRouter()

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "student-calendar-hackathon-app/0.1"

search_queue = ShortQueue()
search_lock = Lock()
last_search = 0.0


def ask(query: dict) -> list[dict]:
    global last_search

    # Max one request a second
    with search_queue, search_lock:
        time.sleep(max(0, last_search + 1 - time.monotonic()))
        text = urlencode({**query, "format": "jsonv2"})
        request = Request(f"{SEARCH_URL}?{text}", headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=10) as response:
                return json.load(response)
        finally:
            last_search = time.monotonic()


@remember()
def search_places(text: str) -> list[dict]:
    return [
        {
            "name": result["display_name"],
            "lat": float(result["lat"]),
            "lng": float(result["lon"]),
        }
        for result in ask({"q": text, "limit": 5})
    ]


# km in each direction
@remember()
def find_nearby(kind: str, lat: float, lng: float, km: float) -> list[dict]:
    up = km / 111
    across = up / max(0.1, math.cos(math.radians(lat)))
    box = (lng - across, lat + up, lng + across, lat - up)
    query = {
        "q": kind,
        "limit": 40,
        "bounded": 1,  # Only inside the box
        "viewbox": ",".join(f"{side:.4f}" for side in box),
    }
    return [
        {
            "name": result["name"],
            "place": result["display_name"][:200],
            "lat": float(result["lat"]),
            "lng": float(result["lon"]),
        }
        for result in ask(query)
        if result.get("name")
    ]


@router.get("/api/places")
def get_places(q: str = Query(min_length=3, max_length=200)):
    try:
        return search_places(" ".join(q.lower().split()))
    except TooBusy:
        raise HTTPException(
            status_code=502, detail="Lots of people are searching. Try again in a few seconds"
        )
    except (OSError, ValueError):
        raise HTTPException(status_code=502, detail="Place search isn't working right now")