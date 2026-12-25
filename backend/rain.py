# Warns people who are walking or biking if it's going to rain on the way.
import json
import time
from datetime import timedelta
from threading import Lock
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Query
from pydantic import NaiveDatetime

from accounts import CurrentUser
from routes import USER_AGENT, TravelMode

router = APIRouter()

# Free for up to 10,000 requests a day, as long as the website links to https://open-meteo.com/
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
KEEP_FOR = 30 * 60  # Seconds.
WAIT_AFTER_ERROR = 60

MIGHT_RAIN = 40  # Percent. Anything less isn't worth a warning.
WILL_RAIN = 70
ADVICE = {
    "walk": {"rain": "take a coat", "snow": "wrap up and watch your step"},
    "bike": {"rain": "take a waterproof", "snow": "think about leaving the bike at home"},
}

HOUR = timedelta(hours=1)

forecast_lock = Lock()
forecasts = {}  # When we asked and what it said, for each spot.
broken_until = 0.0


# The chance of rain and how much snow, for the hour before each time. Times are in the spot's
# own time zone, and it goes about two weeks ahead.
def get_forecast(lat: float, lng: float) -> dict[str, tuple[int, float]]:
    global broken_until

    # The weather's the same a few km away, so only say roughly where they are.
    spot = (round(lat, 1), round(lng, 1))
    with forecast_lock:
        now = time.monotonic()
        asked, forecast = forecasts.get(spot, (None, None))
        if asked is not None and now - asked < KEEP_FOR:
            return forecast
        if now < broken_until:
            raise OSError("The forecast wasn't working a moment ago")

        query = urlencode(
            {
                "latitude": spot[0],
                "longitude": spot[1],
                "hourly": "precipitation_probability,snowfall",
                "forecast_days": 16,
                "timezone": "auto",
            }
        )
        request = Request(f"{FORECAST_URL}?{query}", headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=5) as response:
                hours = json.load(response)["hourly"]
            columns = (hours["time"], hours["precipitation_probability"], hours["snowfall"])
            forecast = {
                hour: (chance, snow or 0)
                for hour, chance, snow in zip(*columns)
                if chance is not None
            }
        except (OSError, ValueError, KeyError, TypeError):
            broken_until = time.monotonic() + WAIT_AFTER_ERROR
            raise OSError("The forecast isn't working")

        for old in [old for old, (asked, _) in forecasts.items() if now - asked >= KEEP_FOR]:
            del forecasts[old]
        forecasts[spot] = (now, forecast)
        return forecast


# Send where and when they're setting off, and when they'll arrive. The warning is null if they
# don't need one, and so is the chance if it's too far ahead to know.
@router.get("/api/rain")
def get_rain(
    user: CurrentUser,
    leave: NaiveDatetime,
    arrive: NaiveDatetime,
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    mode: TravelMode = "walk",
):
    if not timedelta(0) <= arrive - leave <= timedelta(days=1):
        raise HTTPException(status_code=400, detail="Check the times you leave and arrive")
    if mode not in ADVICE:
        return {"chance": None, "warning": None}
    try:
        forecast = get_forecast(lat, lng)
    except OSError:
        raise HTTPException(status_code=502, detail="The weather isn't working right now")

    # Leaving at 8:20 and arriving at 8:45 is in the hour before 9:00.
    hour = leave.replace(minute=0, second=0, microsecond=0) + HOUR
    hours = [hour.isoformat(timespec="minutes")]
    while hour < arrive:
        hour += HOUR
        hours.append(hour.isoformat(timespec="minutes"))
    known = [forecast[hour] for hour in hours if hour in forecast]
    if not known:
        return {"chance": None, "warning": None}

    chance, snow = max(known)
    if chance < MIGHT_RAIN:
        return {"chance": chance, "warning": None}
    weather = "snow" if snow else "rain"
    how_likely = "It'll probably" if chance >= WILL_RAIN else "It might"
    advice = ADVICE[mode][weather]
    return {
        "chance": chance,
        "warning": f"{how_likely} {weather} on the way ({chance}%), so {advice}.",
    }
