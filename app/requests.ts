import type { CalendarEvent } from "./types";

// What the Python backend accepts and returns (see backend/main.py).
export type SavedEvent = CalendarEvent & {
  end?: string;
  lat?: number;
  lng?: number;
};
export type NewEvent = Omit<SavedEvent, "id">;
export type Place = { name: string; lat: number; lng: number };
export type TravelMode = "walk" | "bike" | "drive";
export type Trip = {
  leaveBy: string;
  minutes: number;
  km: number;
  line: [number, number][]; // the way there, as [lat, lng] points
};
export type Clash = { firstId: string; secondId: string; message: string };

export async function listEvents(): Promise<SavedEvent[]> {
  return (await call("GET", "/api/events")).json();
}

export async function addEvent(event: NewEvent) {
  await call("POST", "/api/events", event);
}

export async function updateEvent(id: string, event: NewEvent) {
  await call("PUT", `/api/events/${encodeURIComponent(id)}`, event);
}

export async function deleteEvent(id: string) {
  await call("DELETE", `/api/events/${encodeURIComponent(id)}`);
}

export async function getLeaveBy(event: SavedEvent): Promise<string> {
  const { leaveBy } = await (await call("POST", "/api/leave-by", event)).json();
  return leaveBy;
}

export async function findPlaces(text: string): Promise<Place[]> {
  return (await call("GET", `/api/places?q=${encodeURIComponent(text)}`)).json();
}

// Works for events with a spot on the map. The leave-by uses the real travel time.
export async function getTrip(id: string, from: Place, mode: TravelMode): Promise<Trip> {
  const query = new URLSearchParams({
    fromLat: String(from.lat),
    fromLng: String(from.lng),
    mode,
  });
  return (await call("GET", `/api/events/${encodeURIComponent(id)}/trip?${query}`)).json();
}

// Python can only compare events that have an end time.
export async function getClashes(events: SavedEvent[]): Promise<Clash[]> {
  const timed = events.filter((event) => event.end);
  const { clashes } = await (await call("POST", "/api/clashes", timed)).json();
  return clashes;
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : "Something went wrong.";
}

async function call(method: string, path: string, body?: unknown) {
  const response = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => null);

  if (response?.ok) return response;

  // Python explains errors in "detail": either text or a list of problems.
  const detail = (await response?.json().catch(() => null))?.detail;
  const reason = Array.isArray(detail) ? detail[0]?.msg : detail;
  throw new Error(
    reason?.replace("Value error, ", "") ??
      "The backend isn't responding. Check that it's running, then try again.",
  );
}
