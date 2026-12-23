import { toDay } from "./format";
import type { SavedEvent } from "./requests";

const THREE_HOURS = 3 * 60 * 60_000;

// The event they'd come straight from, if both are on the map. With 3 hours or more in
// between, they've probably been home. Python checks for clashes the same way.
export function eventBefore(events: SavedEvent[], event: SavedEvent) {
  let before: SavedEvent | undefined;
  for (const other of events) {
    if (other.id === event.id) break;
    if (!before || endOf(other) > endOf(before)) before = other;
  }
  if (!before || before.lat === undefined || event.lat === undefined) return undefined;
  return new Date(event.start).getTime() - endOf(before) < THREE_HOURS ? before : undefined;
}

function endOf(event: SavedEvent) {
  return new Date(event.end ?? event.start).getTime();
}

// Whether they'd go from where they are now. Tomorrow's trips start from home.
export function isSoon(event: SavedEvent, now: Date) {
  return (
    event.start.startsWith(toDay(now)) ||
    new Date(event.start).getTime() - now.getTime() < THREE_HOURS
  );
}
