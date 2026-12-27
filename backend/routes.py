import json
import math
import time
from contextlib import closing
from threading import Lock
from typing import Literal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from database import connect
from saved_answers import ShortQueue, remember

RoadMode = Literal["walk", "bike", "drive"]
TravelMode = Literal["walk", "bike", "drive", "transit"]

ROUTE_URL = "https://routing.openstreetmap.de/routed-{mode}/route/v1/driving/{stops}"
TIMES_URL = "https://routing.openstreetmap.de/routed-{mode}/table/v1/driving/{stops}"
USER_AGENT = "student-calendar-hackathon-app/0.1"
SERVICE_MODES = {"walk": "foot", "bike": "bike", "drive": "car"}
MAX_METERS_FROM_ROAD = 1000

route_queue = ShortQueue()
route_lock = Lock()
last_request = 0.0


# None if there's no route
def ask(url: str) -> dict | None:
    global last_request

    # Max one request a second
    with route_queue, route_lock:
        time.sleep(max(0, last_request + 1 - time.monotonic()))
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=10) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 400 and json.load(error).get("code") in ("NoRoute", "NoSegment"):
                return None
            raise
        finally:
            last_request = time.monotonic()


# Somebody's home or event. Anywhere else could be where someone is right now
def is_saved_place(stop: str) -> bool:
    with closing(connect()) as db:
        return db.execute(
            """
            SELECT EXISTS (SELECT 1 FROM events WHERE printf('%.5f,%.5f', lng, lat) = ?1)
                OR EXISTS (SELECT 1 FROM users WHERE printf('%.5f,%.5f', homeLng, homeLat) = ?1)
            """,
            (stop,),
        ).fetchone()[0] == 1


# Stops are "lng,lat"
@remember(can_save=lambda start, *others: is_saved_place(start))
def find_routes(
    start: str, end: str, mode: str, through: str = "", other_ways: bool = False
) -> list[dict]:
    stops = ";".join(stop for stop in (start, through, end) if stop)
    url = ROUTE_URL.format(mode=SERVICE_MODES[mode], stops=stops)
    url += "?overview=full&geometries=geojson"
    if other_ways:
        url += "&alternatives=3"
    if other_ways or through:
        url += "&steps=true"  # For the road names

    data = ask(url)
    if data is None:
        return []

    # Snapped too far from the real place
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


# [minutes, km] or None for each trip. Never saved, as it's from where people are coming from
@remember(can_save=lambda *details: False)
def find_times(
    starts: tuple[str, ...], ends: tuple[str, ...], mode: str
) -> list[list[list[float] | None]]:
    url = TIMES_URL.format(mode=SERVICE_MODES[mode], stops=";".join(starts + ends))
    numbers = [str(number) for number in range(len(starts) + len(ends))]
    url += "?annotations=duration,distance"
    url += "&sources=" + ";".join(numbers[: len(starts)])
    url += "&destinations=" + ";".join(numbers[len(starts) :])
    data = ask(url)
    if data is None:
        return [[None] * len(ends) for _ in starts]

    def is_near(point: dict | None) -> bool:
        return point is not None and point["distance"] <= MAX_METERS_FROM_ROAD

    return [
        [
            [math.ceil(seconds / 60), round(meters / 1000, 1)]
            if seconds is not None and is_near(start) and is_near(end)
            else None
            for seconds, meters, end in zip(times, distances, data["destinations"])
        ]
        for times, distances, start in zip(data["durations"], data["distances"], data["sources"])
    ]


# e.g. Gray's Inn Road, Jamaica Road
def get_roads(route: dict) -> str:
    names = ", ".join(leg.get("summary", "") for leg in route.get("legs", [])).split(", ")
    return ", ".join(dict.fromkeys(name for name in names if name))