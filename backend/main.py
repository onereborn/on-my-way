from datetime import datetime, timedelta

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="OnMyWay")


class CalendarEvent(BaseModel):
    id: str
    title: str
    place: str
    start: datetime
    travelMinutes: int = Field(ge=0)
    readyMinutes: int = Field(ge=0)


def leave_by(start: datetime, travel_minutes: int, ready_minutes: int) -> datetime:
    return start - timedelta(minutes=travel_minutes + ready_minutes)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/leave-by")
def get_leave_by(event: CalendarEvent):
    leave_time = leave_by(event.start, event.travelMinutes, event.readyMinutes)
    return {"leaveBy": leave_time.isoformat(timespec="minutes")}