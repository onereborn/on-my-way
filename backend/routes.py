import json
import math
import time
from functools import lru_cache
from threading import Lock
from typing import Literal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Query
from pydantic import NaiveDatetime

from traffic import drive_minutes

router = APIRouter()

ROUTE_URL = "https://routing.openstreetmap.de/routed-{mode}/route/v1/driving/{start};{end}"
USER_AGENT = "student-calendar-hackathon-app/0.1"
SERVICE_MODES = {"walk": "foot", "bike": "bike", "drive": "car"}
MAX_METERS_FROM_ROAD = 1000

route_lock = Lock()
last_request = 0.0


@lru_cache(maxsize=200)
def find_route(start: str, end: str, mode: str) -> dict | None:
    global last_request

    # The free service allows one request per second, so wait our turn.
    with route_lock:
        time.sleep(max(0, last_request + 1 - time.monotonic()))
        url = ROUTE_URL.format(mode=SERVICE_MODES[mode], start=start, end=end)
        request = Request(
            f"{url}?overview=full&geometries=geojson",
            headers={"User-Agent": USER_AGENT},
        )
        try:
            with urlopen(request, timeout=10) as response:
                data = json.load(response)
        except HTTPError as error:
            if error.code == 400 and json.load(error).get("code") in ("NoRoute", "NoSegment"):
                return None
            raise
        finally:
            last_request = time.monotonic()

    # The service jumps to the nearest road, so ignore answers that start or end far away.
    if any(point["distance"] > MAX_METERS_FROM_ROAD for point in data["waypoints"]):
        return None

    route = data["routes"][0]
    return {
        "minutes": math.ceil(route["duration"] / 60),
        "km": round(route["distance"] / 1000, 1),
        "line": [[lat, lng] for lng, lat in route["geometry"]["coordinates"]],
    }


@router.get("/api/route")
def get_route(
    fromLat: float = Query(ge=-90, le=90),
    fromLng: float = Query(ge=-180, le=180),
    toLat: float = Query(ge=-90, le=90),
    toLng: float = Query(ge=-180, le=180),
    mode: Literal["walk", "bike", "drive"] = "walk",
    arriveBy: NaiveDatetime | None = None,  # Only changes drives, for the traffic.
):
    try:
        route = find_route(
            f"{fromLng:.5f},{fromLat:.5f}", f"{toLng:.5f},{toLat:.5f}", mode
        )
    except (OSError, ValueError, KeyError, IndexError):
        raise HTTPException(status_code=502, detail="Directions aren't working right now")

    if route is None:
        raise HTTPException(status_code=404, detail="No route found between these places")
    if mode == "drive":
        # The service only knows how long it takes with nobody else on the road.
        return {**route, "minutes": drive_minutes(route["minutes"], route["km"], arriveBy)}
    return route