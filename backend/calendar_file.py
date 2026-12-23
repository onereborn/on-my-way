# Reads calendar files (.ics), which most schools and calendar apps let you download.
import hashlib
import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo

DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
MOST_EVENTS = 2000

# Every line looks like DTSTART;TZID=Europe/London:20270112T090000
LINE = re.compile(r'([A-Za-z0-9-]+)((?:;(?:[^":]|"[^"]*")*)?):(.*)')


class CalendarFileError(Exception):
    pass


class Line(NamedTuple):
    options: str
    value: str


class Time(NamedTuple):
    at: datetime
    is_utc: bool = False
    all_day: bool = False


class Result(NamedTuple):
    events: list[dict]
    finished: int  # How many are already over.
    left_out: int  # How many are all day, or make no sense.
    check: list[str]  # The names of any that repeat in a way we can't work out.


# ---------- Reading the file ----------

def split_events(text: str) -> tuple[list[dict[str, list[Line]]], str]:
    if "BEGIN:VCALENDAR" not in text.upper():
        raise CalendarFileError("That isn't a calendar file. Its name should end in .ics")
    events = []
    zone = ""
    inside = []  # An event can have other things inside it, like alarms.
    # Long lines carry on after a line break and a space, so join them up first.
    for text_line in re.split(r"[\r\n]+", re.sub(r"(\r\n|\r|\n)[ \t]", "", text)):
        match = LINE.fullmatch(text_line)
        if match is None:
            continue
        name, options, value = match[1].upper(), match[2], match[3].strip()
        if name == "BEGIN":
            inside.append(value.upper())
            if value.upper() == "VEVENT":
                events.append({})
        elif name == "END":
            if inside:
                inside.pop()
        elif inside and inside[-1] == "VEVENT":
            events[-1].setdefault(name, []).append(Line(options, value))
        elif name == "X-WR-TIMEZONE":
            zone = value
    if len(events) > MOST_EVENTS:
        raise CalendarFileError("That calendar is too big. Try a file with fewer events")
    return events, zone


def read_words(event: dict[str, list[Line]], name: str, otherwise: str) -> str:
    if name not in event:
        return otherwise
    # Commas and new lines are written as \, and \n
    words = re.sub(
        r"\\(.)", lambda found: " " if found[1] in "nN" else found[1], event[name][0].value
    )
    return " ".join(words.split())[:200].strip() or otherwise


def read_time(line: Line) -> Time:
    found = re.fullmatch(r"(\d{8})(?:T(\d{6})(Z?))?", line.value.upper(), re.ASCII)
    if found is None:
        raise ValueError(f"Not a time: {line.value[:40]}")
    day, clock, z = found.groups()
    at = datetime.strptime(day + (clock or "000000"), "%Y%m%d%H%M%S")
    if not 2000 <= at.year < 2100:
        raise ValueError("Check the year")
    named_utc = re.search(r';TZID="?(Etc/)?UTC"?(;|$)', line.options, re.IGNORECASE)
    return Time(at, bool(z or named_utc), clock is None)


def read_times(event: dict[str, list[Line]], name: str) -> list[Time]:
    # These can have several times on one line. A time with a slash is a start and an end.
    return [
        read_time(Line(line.options, value.partition("/")[0].strip()))
        for line in event.get(name, [])
        for value in line.value.split(",")
    ]


def read_length(event: dict[str, list[Line]], start: Time, zone: ZoneInfo | None):
    if "DTEND" in event:
        end = read_time(event["DTEND"][0])
        if end.is_utc == start.is_utc:
            length = end.at - start.at
        else:
            length = to_local(end, zone) - to_local(start, zone)
    elif "DURATION" in event:
        # Like PT1H30M, or P1D for a day.
        found = re.fullmatch(
            r"\+?P(?:(\d{1,4})W)?(?:(\d{1,4})D)?(?:T(?:(\d{1,4})H)?(?:(\d{1,4})M)?(?:(\d{1,4})S)?)?",
            event["DURATION"][0].value.upper(),
            re.ASCII,
        )
        if found is None:
            return None
        weeks, days, hours, minutes, seconds = (int(number or 0) for number in found.groups())
        length = timedelta(days, seconds, 0, 0, minutes, hours, weeks)
    else:
        return None
    return length if length >= timedelta(minutes=1) else None


def read_spot(event: dict[str, list[Line]]) -> tuple[float, float] | None:
    try:
        lat, lng = (float(number) for number in event["GEO"][0].value.split(";"))
    except (KeyError, ValueError):
        return None
    return (lat, lng) if -90 <= lat <= 90 and -180 <= lng <= 180 else None


# ---------- Time zones ----------

def find_zone(name: str) -> ZoneInfo | None:
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        return None


def to_local(time: Time, zone: ZoneInfo | None) -> datetime:
    # Most times are already what the clock on the wall says, so leave those alone.
    if not time.is_utc:
        return time.at
    if zone is None:
        raise CalendarFileError("We couldn't work out the time zone for this file")
    return time.at.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None)


# ---------- Repeats ----------

def read_rule(event: dict[str, list[Line]]) -> dict[str, str] | None:
    # Like FREQ=WEEKLY;BYDAY=MO,WE;COUNT=20. None means it's one we can't work out.
    if len(event["RRULE"]) > 1:
        return None
    pairs = (part.partition("=") for part in event["RRULE"][0].value.upper().split(";") if part)
    rule = {name.strip(): value.strip() for name, _, value in pairs}
    known = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY", "WKST"}
    days = rule.get("BYDAY", "MO").split(",") + [rule.get("WKST", "MO")]
    numbers = (rule.get("INTERVAL", "1"), rule.get("COUNT", "1"))
    if (
        rule.get("FREQ") not in ("DAILY", "WEEKLY")
        or not rule.keys() <= known
        or not set(days) <= set(DAYS)
        or not all(re.fullmatch(r"0*[1-9]\d{0,2}", number, re.ASCII) for number in numbers)
    ):
        return None
    return rule


def repeat(
    start: datetime, rule: dict[str, str], until: datetime, first_day: date
) -> Iterator[datetime]:
    yield start
    every = int(rule.get("INTERVAL", 1))
    count = int(rule.get("COUNT", 0))
    days = {DAYS.index(day) for day in rule["BYDAY"].split(",")} if "BYDAY" in rule else None

    if rule["FREQ"] == "WEEKLY":
        week_start = DAYS.index(rule.get("WKST", "MO"))
        jump = timedelta(weeks=every)
        begin = start - timedelta(days=(start.weekday() - week_start) % 7)
        steps = sorted({(day - week_start) % 7 for day in days or [start.weekday()]})
    else:
        jump = timedelta(days=every)
        begin = start
        steps = [0]

    # Skip the years that are already over, unless we have to count them.
    turn = 0 if count else max(0, (first_day - begin.date()) // jump)
    made = 1
    while True:
        for step in steps:
            at = begin + turn * jump + timedelta(days=step)
            if at > until or made == count:
                return
            if at <= start or (days is not None and at.weekday() not in days):
                continue
            made += 1
            yield at
        turn += 1


# ---------- Putting it together ----------

def list_starts(
    event: dict[str, list[Line]], start: Time, zone: ZoneInfo | None, first_day: date, last_day: date
) -> tuple[set[datetime], bool]:
    starts = {start.at}
    understood = True
    if "RRULE" in event and "RECURRENCE-ID" not in event:
        rule = read_rule(event)
        years_ago = first_day - start.at.date() > timedelta(days=1100)
        if rule is None or ("COUNT" in rule and years_ago):  # Counting that far takes too long.
            understood = False
        else:
            until = datetime(last_day.year, last_day.month, last_day.day, 23, 59)
            if "UNTIL" in rule:
                last = read_time(Line("", rule["UNTIL"]))
                if last.all_day:
                    last = Time(last.at + timedelta(hours=23, minutes=59))
                until = min(until, last.at if start.is_utc else to_local(last, zone))
            # A day early, because changing the time zone can change the day.
            early = first_day - timedelta(days=1)
            starts |= {
                at for at in repeat(start.at, rule, until, first_day) if at.date() >= early
            }
    local = {to_local(Time(at, start.is_utc), zone) for at in starts}
    return local | {to_local(time, zone) for time in read_times(event, "RDATE")}, understood


def read_calendar(text: str, zone_name: str, first_day: date, last_day: date) -> Result:
    file_events, file_zone = split_events(text)
    # Times in UTC need the school's time zone. If the file doesn't say, use the person's own.
    calendar_zone = find_zone(zone_name)
    if file_zone.upper() not in ("UTC", "ETC/UTC", "GMT"):
        calendar_zone = find_zone(file_zone) or calendar_zone

    def zone_of(event: dict[str, list[Line]]) -> ZoneInfo | None:
        named = re.search(r';TZID="?([^";]+)', event["DTSTART"][0].options, re.IGNORECASE)
        return (named and find_zone(named[1])) or calendar_zone

    # When one week is moved or cancelled, it's in the file by itself, so skip the usual one.
    moved = {}
    for event in file_events:
        if "RECURRENCE-ID" in event and "UID" in event and "DTSTART" in event:
            try:
                usual = read_time(event["RECURRENCE-ID"][0])
            except ValueError:
                continue
            at = usual.at.date() if usual.all_day else to_local(usual, zone_of(event))
            moved.setdefault(event["UID"][0].value, set()).add(at)

    events, check = {}, []
    finished = left_out = 0
    for event in file_events:
        if "STATUS" in event and event["STATUS"][0].value.upper() == "CANCELLED":
            continue
        title = read_words(event, "SUMMARY", "Class")
        try:
            start = read_time(event["DTSTART"][0])
            if start.all_day:
                raise ValueError("Nobody has to leave for something that's all day")
            zone = zone_of(event)
            length = read_length(event, start, zone)
            starts, understood = list_starts(event, start, zone, first_day, last_day)
            uid = event["UID"][0].value if "UID" in event else title
            usual = None
            if "RECURRENCE-ID" in event:
                usual = to_local(read_time(event["RECURRENCE-ID"][0]), zone)
            else:
                skip = {
                    time.at.date() if time.all_day else to_local(time, zone)
                    for time in read_times(event, "EXDATE")
                } | moved.get(uid, set())
                starts = {at for at in starts if at not in skip and at.date() not in skip}
        except (KeyError, ValueError, OverflowError):
            left_out += 1
            continue

        if not understood:
            check.append(title)
        starts = sorted(at for at in starts if first_day <= at.date() <= last_day)
        if not starts:
            finished += 1
        for at in starts:
            # The same every time, so uploading a file twice doesn't add everything twice.
            file_id = hashlib.sha256(f"{uid} {usual or at}".encode()).hexdigest()[:32]
            events[file_id] = {
                "fileId": file_id,
                "title": title,
                "place": read_words(event, "LOCATION", "No place given"),
                "start": at,
                "end": at + length if length else None,
                "spot": read_spot(event),
            }
        if len(events) > MOST_EVENTS:
            raise CalendarFileError("That calendar is too big. Try a file with fewer events")
    in_order = sorted(events.values(), key=lambda event: event["start"])
    return Result(in_order, finished, left_out, list(dict.fromkeys(check)))
