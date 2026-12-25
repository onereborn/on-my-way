import json
import math
import time
from functools import lru_cache
from threading import Lock
from typing import Literal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

RoadMode = Literal["walk", "bike", "drive"]
TravelMode = Literal["walk", "bike", "drive", "transit"]  # See transit.py for buses and trains.

ROUTE_URL = "https://routing.openstreetmap.de/routed-{mode}/route/v1/driving/{stops}"
USER_AGENT = "student-calendar-hackathon-app/0.1"
SERVICE_MODES = {"walk": "foot", "bike": "bike", "drive": "car"}
MAX_METERS_FROM_ROAD = 1000

route_lock = Lock()
last_request = 0.0


# Places are text, like "-0.12770,51.53000". The fastest way comes first, and the list is empty
# if there's no way to get there. "through" is a spot to go through on the way.
@lru_cache(maxsize=200)
def find_routes(
    start: str, end: str, mode: str, through: str = "", other_ways: bool = False
) -> list[dict]:
    global last_request

    stops = ";".join(stop for stop in (start, through, end) if stop)
    url = ROUTE_URL.format(mode=SERVICE_MODES[mode], stops=stops)
    url += "?overview=full&geometries=geojson"
    if other_ways:
        url += "&alternatives=3"
    if other_ways or through:
        url += "&steps=true"  # Adds the names of the main roads.

    # The free service allows one request per second, so wait our turn.
    with route_lock:
        time.sleep(max(0, last_request + 1 - time.monotonic()))
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=10) as response:
                data = json.load(response)
        except HTTPError as error:
            if error.code == 400 and json.load(error).get("code") in ("NoRoute", "NoSegment"):
                return []
            raise
        finally:
            last_request = time.monotonic()

    # The service jumps to the nearest road, so ignore answers that start or end far away.
    if any(point["distance"] > MAX_METERS_FROM_ROAD for point in data["waypoints"]):
        return []

    return [
        {
            "minutes": math.ceil(route["duration"] / 60),
            "km": round(route["distance"] / 1000, 1),
            "line": [[lat, lng] for lng, lat in route["geometry"]["coordinates"]],
            "roads": get_roads(route),
        }
        for route in data["routes"]
    ]


# The main roads on the way, like "Gray's Inn Road, Jamaica Road", to tell two ways apart.
def get_roads(route: dict) -> str:
    names = ", ".join(leg.get("summary", "") for leg in route.get("legs", [])).split(", ")
    return ", ".join(dict.fromkeys(name for name in names if name))