"use client";

import { useEffect, useState } from "react";
import { formatDate } from "./format";
import { getLeaveBy, type Place, type SavedEvent, type TravelMode } from "./requests";
import { useFormatTime } from "./settings";
import { useTrip } from "./useTrip";

// The events on the day picked in the calendar.
export default function DayPanel({
  day,
  events,
  nextId,
  nextLeaveBy,
  from,
  mode,
  onEdit,
  onDelete,
}: {
  day: string; // like "2027-01-08"
  events?: SavedEvent[]; // missing until they have loaded
  nextId?: string;
  nextLeaveBy?: string; // from the map, so the next event matches the blue panel
  from?: Place;
  mode: TravelMode;
  onEdit: (event: SavedEvent) => void;
  onDelete: (event: SavedEvent) => void;
}) {
  return (
    <section className="border-b border-line px-4 py-6 md:pr-8 md:pl-10">
      {/* The time stops the browser reading the day as UTC. */}
      <h2 className="text-[1.625rem]/9">{formatDate(`${day}T00:00`)}</h2>
      {events?.length === 0 && (
        <p className="mt-2 text-quiet">No events on this day.</p>
      )}
      {events && events.length > 0 && (
        <ul className="mt-2 space-y-6">
          {events.map((event) => (
            <DayEvent
              key={event.id}
              event={event}
              isNext={event.id === nextId}
              nextLeaveBy={nextLeaveBy}
              from={from}
              mode={mode}
              onEdit={() => onEdit(event)}
              onDelete={() => onDelete(event)}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

function DayEvent({
  event,
  isNext,
  nextLeaveBy,
  from,
  mode,
  onEdit,
  onDelete,
}: {
  event: SavedEvent;
  isNext: boolean;
  nextLeaveBy?: string;
  from?: Place;
  mode: TravelMode;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const formatTime = useFormatTime();
  const [typedLeaveBy, setLeaveBy] = useState<string>();
  // The map has already found the way to the next event, so don't ask again.
  const { trip } = useTrip(isNext ? undefined : event, from, mode);
  const mapLeaveBy = isNext ? nextLeaveBy : trip?.leaveBy;
  // Older events can have minutes that were typed in. With neither, nobody knows.
  const leaveBy = mapLeaveBy ?? (event.travelMinutes > 0 ? typedLeaveBy : undefined);

  useEffect(() => {
    if (event.travelMinutes === 0) return;
    let current = true;
    getLeaveBy(event).then(
      (time) => current && setLeaveBy(time),
      () => current && setLeaveBy(undefined),
    );
    return () => {
      current = false;
    };
  }, [event]);

  return (
    <li>
      <div className="flex justify-between gap-4">
        <div className="wrap-anywhere">
          <h3 className="text-xl">{event.title}</h3>
          <p className="text-quiet">{event.place}</p>
        </div>
        <div className="shrink-0 text-right">
          <p className="text-xl">{formatTime(event.start)}</p>
          {leaveBy && <p className="text-accent">Leave by {formatTime(leaveBy)}</p>}
        </div>
      </div>
      <div className="mt-4 flex gap-2">
        <button
          aria-label={`Edit ${event.title}`}
          onClick={onEdit}
          className="h-11.5 border border-[#767676] px-4.5"
        >
          Edit
        </button>
        <button
          aria-label={`Delete ${event.title}`}
          onClick={onDelete}
          className="h-11.5 px-4.5 text-[#a3171b]"
        >
          Delete
        </button>
      </div>
    </li>
  );
}
