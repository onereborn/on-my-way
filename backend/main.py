from datetime import timedelta

from fastapi import FastAPI
from pydantic import BaseModel, Field, NaiveDatetime, model_validator

app = FastAPI(title="OnMyWay")


class CalendarEvent(BaseModel):
    id: str
    title: str
    place: str
    start: NaiveDatetime
    travelMinutes: int = Field(ge=0)
    readyMinutes: int = Field(ge=0)


class TimedEvent(CalendarEvent):
    end: NaiveDatetime

    @model_validator(mode="after")
    def check_end(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


def leave_by(start: NaiveDatetime, travel_minutes: int, ready_minutes: int) -> NaiveDatetime:
    return start - timedelta(minutes=travel_minutes + ready_minutes)


def find_clashes(events: list[TimedEvent]) -> list[dict]:
    clashes = []
    ordered = sorted(events, key=lambda event: event.start)
    if not ordered:
        return clashes

    previous = ordered[0]
    for event in ordered[1:]:
        gap = int((event.start - previous.end).total_seconds() // 60)

        if gap < 0:
            message = f"{event.title} starts before {previous.title} ends."
        elif gap < event.travelMinutes:
            message = (
                f"{previous.title} ends {gap} min before {event.title} starts, "
                f"but it takes {event.travelMinutes} min to get there."
            )
        else:
            message = None

        if message:
            clashes.append(
                {
                    "firstId": previous.id,
                    "secondId": event.id,
                    "minutesShort": event.travelMinutes - gap,
                    "message": message,
                }
            )

        if event.end > previous.end:
            previous = event

    return clashes


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/leave-by")
def get_leave_by(event: CalendarEvent):
    leave_time = leave_by(event.start, event.travelMinutes, event.readyMinutes)
    return {"leaveBy": leave_time.isoformat(timespec="minutes")}


@app.post("/api/clashes")
def get_clashes(events: list[TimedEvent]):
    return {"clashes": find_clashes(events)}