"use client";

import { useEffect, useState } from "react";
import { eventBefore } from "./dayOrder";
import { formatDate, formatLength } from "./format";
import {
  getLeaveBy,
  type Answer,
  type Place,
  type SavedEvent,
  type TravelMode,
} from "./requests";
import { useFormatTime, ways } from "./settings";
import { answerNames, useGuests } from "./useGuests";
import { usePlaceOf, useTrip } from "./useTrip";

// The events on the day picked in the calendar.
export default function DayPanel({
  day,
  events: allEvents,
  nextId,
  nextLeaveBy,
  from,
  mode,
  onEdit,
  onInvite,
  onDelete,
  onNotGoing,
}: {
  day: string; // like "2027-01-08"
  events?: SavedEvent[]; // on every day, and missing until they have loaded
  nextId?: string;
  nextLeaveBy?: string; // from the map, so the next event matches the blue panel
  from?: Place;
  mode: TravelMode;
  onEdit: (event: SavedEvent) => void;
  onInvite: (event: SavedEvent) => void;
  onDelete: (event: SavedEvent) => void;
  onNotGoing: (event: SavedEvent) => void; // for events they were invited to
}) {
  const events = allEvents?.filter((event) => event.start.startsWith(day));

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
              before={allEvents && eventBefore(allEvents, event)}
              isNext={event.id === nextId}
              nextLeaveBy={nextLeaveBy}
              from={from}
              mode={mode}
            >
              {event.host ? (
                <Action
                  label="Not going"
                  title={event.title}
                  onClick={() => onNotGoing(event)}
                  className="border border-edge"
                />
              ) : (
                <>
                  <Action
                    label="Edit"
                    title={event.title}
                    onClick={() => onEdit(event)}
                    className="border border-edge"
                  />
                  <Action
                    label="Invite"
                    title={event.title}
                    onClick={() => onInvite(event)}
                    className="border border-edge"
                  />
                  <Action
                    label="Delete"
                    title={event.title}
                    onClick={() => onDelete(event)}
                    className="text-danger"
                  />
                </>
              )}
            </DayEvent>
          ))}
        </ul>
      )}
    </section>
  );
}

function DayEvent({
  event,
  before,
  isNext,
  nextLeaveBy,
  from,
  mode,
  children,
}: {
  event: SavedEvent;
  before?: SavedEvent; // the one they'd come straight from
  isNext: boolean;
  nextLeaveBy?: string;
  from?: Place;
  mode: TravelMode;
  children: React.ReactNode; // its buttons
}) {
  const formatTime = useFormatTime();
  const [typedLeaveBy, setLeaveBy] = useState<string>();
  const { guests = [] } = useGuests(event);
  const placeBefore = usePlaceOf(before);
  // The map has already found the way to the next event, so don't ask again.
  const { trip } = useTrip(isNext ? undefined : event, placeBefore ?? from, mode);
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
          {before && trip && (
            <p className="text-quiet">
              {formatLength(trip.minutes)} {ways[mode]} from {before.title}
            </p>
          )}
          {event.host && <p className="text-quiet">{event.host} invited you</p>}
          {(["accepted", "waiting", "declined"] satisfies Answer[]).map((answer) => {
            const names = guests
              .filter((guest) => guest.answer === answer)
              .map((guest) => guest.username);
            return (
              names.length > 0 && (
                <p key={answer} className="text-quiet">
                  {answerNames[answer]}: {names.join(", ")}
                </p>
              )
            );
          })}
        </div>
        <div className="shrink-0 text-right">
          <p className="text-xl">{formatTime(event.start)}</p>
          {leaveBy && <p className="text-mark">Leave by {formatTime(leaveBy)}</p>}
        </div>
      </div>
      <div className="mt-4 flex gap-2">{children}</div>
    </li>
  );
}

function Action({
  label,
  title,
  onClick,
  className,
}: {
  label: string;
  title: string; // of the event, for screen readers
  onClick: () => void;
  className: string;
}) {
  return (
    <button aria-label={`${label} ${title}`} onClick={onClick} className={`h-11.5 px-4.5 ${className}`}>
      {label}
    </button>
  );
}
