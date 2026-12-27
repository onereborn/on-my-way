import hashlib
import json
import math
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, NaiveDatetime, model_validator

from accounts import CurrentUser, MaybeUser
from database import connect
from routes import RoadMode, TravelMode, find_routes
from saved_answers import TooBusy
from traffic import drive_minutes
from transit import find_journeys, get_time_at, make_journey, make_step

router = APIRouter()

SAME_PLACE = 150  # Meters. GPS is never exact
ON_THE_WAY = 100
WALKABLE = 1000  # Shorter trips are just a walk
MOST_PICKS = 50  # Per person

Spot = tuple[float, float]  # lat, lng


class Through(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


# Either an id from the list or a spot to go through
class PickWay(BaseModel):
    fromLat: float = Field(ge=-90, le=90)
    fromLng: float = Field(ge=-180, le=180)
    toLat: float = Field(ge=-90, le=90)
    toLng: float = Field(ge=-180, le=180)
    mode: RoadMode = "walk"  # Transit changes every day
    id: str | None = None
    through: Through | None = None
    onlyOn: date | None = None  # None = every day

    @model_validator(mode="after")
    def check_way(self):
        if (self.id is None) == (self.through is None):
            raise ValueError("Send an id or a spot to go through, but not both")
        return self


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS ways (
                userId TEXT NOT NULL,
                mode TEXT NOT NULL,
                fromLat REAL NOT NULL,
                fromLng REAL NOT NULL,
                toLat REAL NOT NULL,
                toLng REAL NOT NULL,
                onlyOn TEXT,
                route TEXT NOT NULL
            )
            """
        )


create_table()


def to_stop(spot: Spot) -> str:
    return f"{spot[1]:.5f},{spot[0]:.5f}"


# Returns meters away and position along the line (2.5 = halfway from the 3rd to 4th point)
def find_on_line(spot: Spot, line: list) -> tuple[float, float]:
    lat, lng = spot
    width = math.cos(math.radians(lat))  # Longitude shrinks towards the poles
    closest = (math.inf, 0.0)
    for index in range(len(line) - 1):
        (lat1, lng1), (lat2, lng2) = line[index], line[index + 1]
        x, y = (lng1 - lng) * width, lat1 - lat
        across, up = (lng2 - lng1) * width, lat2 - lat1
        length = across * across + up * up
        part = min(1, max(0, -(x * across + y * up) / length)) if length else 0
        meters = math.hypot(x + part * across, y + part * up) * 111_320
        if meters < closest[0]:
            closest = (meters, index + part)
    return closest


def get_meters(spot: Spot, other: Spot) -> float:
    return find_on_line(spot, [other, other])[0]


def get_length(line: list) -> float:
    return sum(get_meters(line[index], line[index + 1]) for index in range(len(line) - 1))


# Small differences don't count
def is_same_way(one: dict, other: dict) -> bool:
    if abs(one["km"] - other["km"]) > 0.3:
        return False
    for line, against in ((one["line"], other["line"]), (other["line"], one["line"])):
        for spot in line[:: len(line) // 50 + 1]:
            if find_on_line(spot, against)[0] > SAME_PLACE:
                return False
    return True


def get_spot(line: list, along: float) -> Spot:
    index = min(int(along), len(line) - 2)
    (lat1, lng1), (lat2, lng2) = line[index], line[index + 1]
    part = along - index
    return round(lat1 + (lat2 - lat1) * part, 5), round(lng1 + (lng2 - lng1) * part, 5)


def cut_route(route: dict, along: float) -> dict:
    line = route["line"]
    left = [list(get_spot(line, along)), *line[min(int(along), len(line) - 2) + 1 :]]
    share = get_length(left) / (get_length(line) or 1)
    return {
        **route,
        "line": left,
        "minutes": math.ceil(route["minutes"] * share),
        "km": round(route["km"] * share, 1),
    }


def get_id(route: dict) -> str:
    return hashlib.sha256(json.dumps(route["line"]).encode()).hexdigest()[:16]


def find_pick(
    user: dict | None, start: Spot, end: Spot, mode: str, day: date | None
) -> tuple[dict | None, str | None]:
    if user is None:
        return None, None
    with closing(connect()) as db:
        # Single days first
        rows = db.execute(
            """
            SELECT * FROM ways
            WHERE userId = ? AND mode = ? AND (onlyOn IS NULL OR onlyOn = ?)
            ORDER BY onlyOn IS NULL
            """,
            (user["id"], mode, day and day.isoformat()),
        ).fetchall()
    rows = [row for row in rows if get_meters((row["toLat"], row["toLng"]), end) <= SAME_PLACE]

    for row in rows:
        if get_meters((row["fromLat"], row["fromLng"]), start) <= SAME_PLACE:
            return json.loads(row["route"]), row["onlyOn"]

    # Already on the way
    for row in rows:
        route = json.loads(row["route"])
        meters, along = find_on_line(start, route["line"])
        if meters <= ON_THE_WAY:
            return cut_route(route, along), row["onlyOn"]
    return None, None


def to_answer(route: dict, mode: str, arrive_by: NaiveDatetime | None) -> dict:
    if mode == "transit":
        return {name: value for name, value in route.items() if name != "roads"}
    minutes = route["minutes"]
    if mode == "drive":
        # Add traffic
        minutes = drive_minutes(minutes, route["km"], arrive_by)
    return {"minutes": minutes, "km": route["km"], "line": route["line"]}


def ask_for_routes(
    start: Spot, end: Spot, mode: str, through: Spot | None = None, other_ways: bool = False
) -> list[dict]:
    middle = to_stop(through) if through else ""
    try:
        routes = find_routes(to_stop(start), to_stop(end), mode, middle, other_ways)
    except TooBusy:
        raise HTTPException(
            status_code=502, detail="Lots of people want directions. Try again in a few seconds"
        )
    except (OSError, ValueError, KeyError, IndexError):
        raise HTTPException(status_code=502, detail="Directions aren't working right now")
    if not routes:
        problem = "No route found between these places"
        if through:
            problem = "There's no way through there"
        raise HTTPException(status_code=404, detail=problem)
    return routes


# minutes = how long before the event to leave, or until arrival if there's no time
def ask_for_journeys(
    user: dict | None, start: Spot, end: Spot, when: datetime | None, arriving: bool = True
) -> list[dict]:
    if user is None:
        raise HTTPException(status_code=401, detail="Log in to see bus and train times")
    if when is None:
        when, arriving = get_time_at(end), False

    if get_meters(start, end) < WALKABLE:
        walk = get_my_route(user, start, end, "walk", when)
        length = timedelta(minutes=walk["minutes"])
        leave, arrive = (when - length, when) if arriving else (when, when + length)
        times = (leave.isoformat(timespec="minutes"), arrive.isoformat(timespec="minutes"))
        journeys = [make_journey([make_step("walk", *times, walk["line"])])]
    else:
        journeys = find_journeys(start, end, when, arriving)

    answers = []
    for journey in journeys:
        if arriving:
            length = when - datetime.fromisoformat(journey["leaveAt"])
        else:
            length = datetime.fromisoformat(journey["arriveAt"]) - when
        minutes = math.ceil(length.total_seconds() / 60)
        km = round(get_length(journey["line"]) / 1000, 1)
        answers.append({"minutes": minutes, "km": km, **journey})
    return answers


# Their pick, or the fastest
def get_my_route(
    user: dict | None,
    start: Spot,
    end: Spot,
    mode: str,
    arrive_by: NaiveDatetime | None = None,
) -> dict:
    if mode == "transit":
        return to_answer(ask_for_journeys(user, start, end, arrive_by)[0], mode, arrive_by)
    pick, _ = find_pick(user, start, end, mode, arrive_by and arrive_by.date())
    return to_answer(pick or ask_for_routes(start, end, mode)[0], mode, arrive_by)


@router.get("/api/route")
def get_route(
    user: MaybeUser,
    fromLat: float = Query(ge=-90, le=90),
    fromLng: float = Query(ge=-180, le=180),
    toLat: float = Query(ge=-90, le=90),
    toLng: float = Query(ge=-180, le=180),
    mode: TravelMode = "walk",
    # For traffic, timetables and single-day picks
    arriveBy: NaiveDatetime | None = None,
):
    return get_my_route(user, (fromLat, fromLng), (toLat, toLng), mode, arriveBy)


# Up to three, plus their pick if it's different
@router.get("/api/ways")
def list_ways(
    user: CurrentUser,
    fromLat: float = Query(ge=-90, le=90),
    fromLng: float = Query(ge=-180, le=180),
    toLat: float = Query(ge=-90, le=90),
    toLng: float = Query(ge=-180, le=180),
    mode: TravelMode = "walk",
    arriveBy: NaiveDatetime | None = None,
):
    start, end = (fromLat, fromLng), (toLat, toLng)
    if mode == "transit":
        routes = ask_for_journeys(user, start, end, arriveBy)
    else:
        routes = list(ask_for_routes(start, end, mode, other_ways=True))
    pick, only_on = find_pick(user, start, end, mode, arriveBy and arriveBy.date())

    picked = 0
    if pick:
        same = [index for index, route in enumerate(routes) if is_same_way(route, pick)]
        if not same:
            routes.append(pick)
        picked = same[0] if same else len(routes) - 1

    ways = []
    for index, route in enumerate(routes):
        way = to_answer(route, mode, arriveBy)
        leave = arriveBy and arriveBy - timedelta(minutes=way["minutes"])
        ways.append(
            {
                "id": get_id(route),
                **way,
                "leaveBy": leave and leave.isoformat(timespec="minutes"),
                "roads": route["roads"],
                "picked": index == picked,
            }
        )
    return {"ways": ways, "onlyOn": only_on}


@router.put("/api/ways", status_code=204)
def pick_way(way: PickWay, user: CurrentUser):
    start, end = (way.fromLat, way.fromLng), (way.toLat, way.toLng)
    is_usual = False
    if way.through:
        route = ask_for_routes(start, end, way.mode, (way.through.lat, way.through.lng))[0]
    else:
        routes = ask_for_routes(start, end, way.mode, other_ways=True)
        pick, _ = find_pick(user, start, end, way.mode, way.onlyOn)
        choices = [*routes, pick] if pick else routes
        route = next((route for route in choices if get_id(route) == way.id), None)
        if route is None:
            raise HTTPException(status_code=409, detail="That way has changed, so pick again")
        is_usual = route is routes[0]

    only_on = way.onlyOn and way.onlyOn.isoformat()
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")  # avoids races
        old = db.execute(
            "SELECT rowid, * FROM ways WHERE userId = ? AND mode = ?", (user["id"], way.mode)
        ).fetchall()
        for row in old:
            same_start = get_meters((row["fromLat"], row["fromLng"]), start) <= SAME_PLACE
            same_end = get_meters((row["toLat"], row["toLng"]), end) <= SAME_PLACE
            # Every-day picks replace single days
            if same_start and same_end and only_on in (None, row["onlyOn"]):
                db.execute("DELETE FROM ways WHERE rowid = ?", (row["rowid"],))

        # The usual way is the default anyway
        if only_on or not is_usual:
            db.execute(
                "INSERT INTO ways VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user["id"], way.mode, *start, *end, only_on, json.dumps(route)),
            )
        db.execute(
            """
            DELETE FROM ways WHERE userId = ? AND rowid NOT IN (
                SELECT rowid FROM ways WHERE userId = ? ORDER BY rowid DESC LIMIT ?
            )
            """,
            (user["id"], user["id"], MOST_PICKS),
        )
