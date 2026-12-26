# https://transitous.org needs CONTACT_URL, a link to https://transitous.org/sources/
# and fewer than 720 searches a day
import json
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from routes import USER_AGENT
from settings import get_setting, is_online

API = "https://api.transitous.org/api"
MOST_SEARCHES = 700  # Per day, for everyone
WAIT_AFTER_ERROR = 60  # Seconds
KEEP_FOR = 12 * 60 * 60
KEEP_SOON_FOR = 10 * 60  # Buses can be late
SOON = 3 * 60 * 60

LONGEST_WAIT = timedelta(hours=2)  # Arriving earlier than this is no use
CHANGE_COST = timedelta(minutes=5)  # A change has to save more than this

MODES = {
    "WALK": "walk",
    "BUS": "bus",
    "COACH": "bus",
    "TRAM": "tram",
    "SUBWAY": "subway",
    "SUBURBAN": "train",
    "RAIL": "train",
    "REGIONAL_RAIL": "train",
    "REGIONAL_FAST_RAIL": "train",
    "HIGHSPEED_RAIL": "train",
    "LONG_DISTANCE": "train",
    "NIGHT_RAIL": "train",
    "FERRY": "ferry",
}

Spot = tuple[float, float]  # lat, lng

transit_lock = Lock()
searches = deque()  # Times of recent searches
saved = {}
broken_until = 0.0


def ask(path: str, query: dict):
    contact = get_setting("CONTACT_URL")
    if is_online() and not contact:
        raise HTTPException(status_code=502, detail="Bus and train times aren't set up yet")
    agent = f"{USER_AGENT} ({contact})" if contact else USER_AGENT
    request = Request(f"{API}/{path}?{urlencode(query)}", headers={"User-Agent": agent})
    with urlopen(request, timeout=10) as response:
        return json.load(response)


@lru_cache(maxsize=1000)
def find_zone(lat: float, lng: float) -> ZoneInfo | None:
    for place in ask("v1/reverse-geocode", {"place": f"{lat},{lng}"}):
        if place.get("tz"):
            return ZoneInfo(place["tz"])
    return None  # Nothing there, e.g. the sea


# Polyline format:
# https://developers.google.com/maps/documentation/utilities/polylinealgorithm
def read_line(text: str, precision: int) -> list[list[float]]:
    numbers = []
    number = shift = 0
    for letter in text:
        part = ord(letter) - 63
        number |= (part & 31) << shift
        shift += 5
        if part < 32:
            numbers.append(~(number >> 1) if number & 1 else number >> 1)
            number = shift = 0

    line = []
    lat = lng = 0
    for up, across in zip(numbers[::2], numbers[1::2]):  # Stored as differences
        lat += up
        lng += across
        line.append([round(lat / 10**precision, 5), round(lng / 10**precision, 5)])
    return line


def make_step(mode: str, leave_at: str, arrive_at: str, line: list, **details) -> dict:
    step = {"mode": mode, "name": None, "towards": None, "from": None, "to": None, "stops": None}
    return {**step, **details, "leaveAt": leave_at, "arriveAt": arrive_at, "line": line}


def make_journey(steps: list[dict], changes: int = 0) -> dict:
    return {
        "leaveAt": steps[0]["leaveAt"],
        "arriveAt": steps[-1]["arriveAt"],
        "changes": changes,
        "steps": steps,
        "line": [spot for step in steps for spot in step["line"]],
        "roads": ", ".join(step["name"] for step in steps if step["name"]),
    }


def read_journey(found: dict, zone: ZoneInfo) -> dict:
    def to_local(text: str) -> str:
        local = datetime.fromisoformat(text).astimezone(zone)
        return local.replace(tzinfo=None).isoformat(timespec="minutes")

    steps = []
    for leg in found["legs"]:
        start, end = leg["from"], leg["to"]
        mode = MODES.get(leg["mode"], "other")
        if mode == "walk" and start["name"] == end["name"]:
            continue  # Same station
        line = read_line(leg["legGeometry"]["points"], leg["legGeometry"]["precision"])
        details = {
            # Not a stop
            "from": None if start["name"] == "START" else start["name"],
            "to": None if end["name"] == "END" else end["name"],
        }
        if mode != "walk":
            names = (leg.get("routeShortName"), leg.get("routeLongName"), leg.get("displayName"))
            details["name"] = next((name for name in names if name), None)
            details["towards"] = leg.get("headsign") or None
            details["stops"] = len(leg.get("intermediateStops") or []) + 1
        steps.append(
            make_step(
                mode,
                to_local(leg["startTime"]),
                to_local(leg["endTime"]),
                line or [[start["lat"], start["lon"]], [end["lat"], end["lon"]]],
                **details,
            )
        )
    return make_journey(steps, found.get("transfers", 0))


# Stops asking for a minute after an error
def try_asking(find, *details):
    global broken_until

    problem = HTTPException(status_code=502, detail="Bus and train times aren't working right now")
    if time.monotonic() < broken_until:
        raise problem
    try:
        return find(*details)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        broken_until = time.monotonic() + WAIT_AFTER_ERROR
        raise problem


def get_time_at(spot: Spot) -> datetime:
    zone = try_asking(find_zone, *spot) or timezone.utc
    return datetime.now(zone).replace(tzinfo=None, second=0, microsecond=0)


# None if the timetable isn't out yet
def search(start: Spot, end: Spot, when: datetime, arriving: bool) -> list[dict] | None:
    zone = find_zone(*end)
    if zone is None:
        return []
    query = {
        "fromPlace": f"{start[0]},{start[1]}",
        "toPlace": f"{end[0]},{end[1]}",
        "time": when.replace(tzinfo=zone).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "arriveBy": str(arriving).lower(),
        "timetableView": "false",  # Best options only
        "detailedTransfers": "false",
    }
    try:
        found = ask("v5/plan", query)
    except HTTPError as error:
        if error.code == 400 and b"timetable window" in error.read():
            return None
        raise

    journeys = []
    for one in [*found["itineraries"], *found["direct"]]:  # direct = walking only
        journey = read_journey(one, zone)
        leave = datetime.fromisoformat(journey["leaveAt"])
        arrive = datetime.fromisoformat(journey["arriveAt"])
        if (when - arrive if arriving else leave - when) <= LONGEST_WAIT:
            cost = journey["changes"] * CHANGE_COST
            order = (when - leave if arriving else arrive - when) + cost
            journeys.append((order, when - leave, len(journeys), journey))
    return [journey for *_, journey in sorted(journeys)[:3]]


# Up to three, best first
def find_journeys(start: Spot, end: Spot, when: datetime, arriving: bool = True) -> list[dict]:
    # About 100 m
    start = (round(start[0], 3), round(start[1], 3))
    end = (round(end[0], 5), round(end[1], 5))
    key = (start, end, when if arriving else None)
    with transit_lock:
        now = time.monotonic()
        until, asked_for, journeys = saved.get(key, (0, when, []))
        # Reuse until that bus leaves
        still_right = arriving or not journeys or (
            asked_for <= when <= datetime.fromisoformat(journeys[0]["leaveAt"])
        )
        if now >= until or not still_right:
            while searches and now - searches[0] >= 24 * 60 * 60:
                searches.popleft()
            if len(searches) >= MOST_SEARCHES:
                raise HTTPException(
                    status_code=502,
                    detail="Too many people are checking bus and train times. Try again later",
                )
            searches.append(now)
            journeys = try_asking(search, start, end, when, arriving)

            left = (when - get_time_at(end)).total_seconds()
            for old in [old for old, (until, *_) in saved.items() if now >= until]:
                del saved[old]
            keep_for = KEEP_FOR
            if not arriving or abs(left) < SOON:
                keep_for = KEEP_SOON_FOR
            elif left > 0:
                keep_for = max(KEEP_SOON_FOR, min(KEEP_FOR, left - SOON))  # Until it's soon
            saved[key] = (now + keep_for, when, journeys)

    if journeys is None:
        raise HTTPException(
            status_code=404, detail="Bus and train times aren't out for that day yet"
        )
    if not journeys:
        raise HTTPException(
            status_code=404, detail="There are no buses or trains that get there at that time"
        )
    return journeys
