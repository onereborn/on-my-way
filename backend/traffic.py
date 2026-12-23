import math
from datetime import datetime, timedelta

# How much longer a drive takes than on an empty road, in percent, for each hour from
# midnight to 11pm. It's the average of London, Manchester, New York, Chicago and
# Houston in 2025, from https://www.tomtom.com/traffic-index/
WEEKDAY = [11, 7, 4, 2, 1, 6, 23, 49, 65, 56, 50, 51, 55, 55, 61, 73, 84, 84, 67, 46, 33, 27, 26, 21]
WEEKEND = [24, 16, 12, 7, 4, 2, 4, 8, 14, 22, 32, 41, 49, 54, 56, 56, 56, 55, 53, 46, 37, 31, 30, 26]

PARKING_MINUTES = 5
WALK_MINUTES_PER_KM = 12


def drive_minutes(empty_road: int, km: float, arrive_by: datetime | None) -> int:
    if arrive_by is None:
        extra = WEEKDAY[12]  # We don't know when, so use the middle of a normal day.
    else:
        # The traffic halfway there, as rush hour can be over by the time they arrive.
        halfway = arrive_by - timedelta(minutes=empty_road / 2)
        hours = WEEKEND if halfway.weekday() >= 5 else WEEKDAY
        extra = hours[halfway.hour]

    # Motorways only slow down about half as much as streets do, so work out which this
    # is from the speed: streets are up to 55 km/h, and motorways are 110 km/h.
    speed = km / max(empty_road, 1) * 60
    share = min(1, max(0.5, 1 - (speed - 55) / 110))

    drive = math.ceil(empty_road * (1 + extra / 100 * share)) + PARKING_MINUTES
    # For somewhere very close, it's quicker to leave the car and walk.
    return min(drive, math.ceil(km * WALK_MINUTES_PER_KM))
